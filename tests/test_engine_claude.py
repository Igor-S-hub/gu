import json
import subprocess
from pathlib import Path

import pytest

from gu_pipeline import engine

FIX = Path(__file__).parent / "fixtures" / "claude"
OK_STREAM = (FIX / "stream_ok.jsonl").read_text(encoding="utf-8")
UNKNOWN_EFFORT_STDERR = (FIX / "stderr_unknown_effort.txt").read_text(encoding="utf-8")
SID = "1c890983-b7d9-4ac4-9e04-1f2bf06da956"


def events(stream=OK_STREAM):
    return [json.loads(l) for l in stream.splitlines()]


def dump(evs):
    return "\n".join(json.dumps(e) for e in evs) + "\n"


def with_result(**changes):
    evs = events()
    for e in evs:
        if e["type"] == "result":
            e.update(changes)
    return dump(evs)


# The limit-hit shapes are synthetic (spec, Further Notes): the real one has not been captured.
def limit_hit(text):
    return with_result(is_error=True, result=text)


def invocation(tmp_path, model="claude-haiku-5-5", effort="low", message="Reply with the word ok."):
    role = tmp_path / "role.md"
    role.write_text("You are terse.\n", encoding="utf-8")
    return engine.build_invocation("step", role, model, effort, message, tmp_path, engine="claude")


class Fake:
    def __init__(self, monkeypatch, stdout="", stderr="", code=0, exc=None):
        self.calls = []

        def runner(argv, **kw):
            self.calls.append((argv, kw))
            if exc:
                raise exc
            return subprocess.CompletedProcess(argv, code, stdout, stderr)

        monkeypatch.setattr(subprocess, "run", runner)


def run(tmp_path, monkeypatch, stdout=OK_STREAM, stderr="", code=0, exc=None, usage=True):
    fake = Fake(monkeypatch, stdout, stderr, code, exc)
    res = engine.run(invocation(tmp_path), usage_path=tmp_path / "usage.jsonl")
    return res, fake


# --- argv and environment -------------------------------------------------------------------------------------

def test_argv_carries_every_isolation_flag(tmp_path):
    inv = invocation(tmp_path, model="m-x", effort="e-y")
    a = inv.argv
    assert a[:2] == ["claude", "-p"]
    assert a[a.index("--output-format") + 1] == "stream-json" and "--verbose" in a
    assert a[a.index("--model") + 1] == "m-x"
    assert a[a.index("--effort") + 1] == "e-y"
    assert a[a.index("--system-prompt-file") + 1] == str((tmp_path / "role.md").resolve())
    assert a[a.index("--tools") + 1] == ""
    assert a[a.index("--setting-sources") + 1] == ""
    assert "--strict-mcp-config" in a and "--no-session-persistence" in a
    assert "--bare" not in a
    assert inv.stdin == "Reply with the word ok." and inv.engine == "claude"


def test_call_sends_message_on_stdin_and_strips_the_overriding_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_EFFORT_LEVEL", "max")
    monkeypatch.setenv("ANTHROPIC_MODEL", "other")
    monkeypatch.setenv("KEEP_ME", "1")
    _, fake = run(tmp_path, monkeypatch)
    argv, kw = fake.calls[0]
    assert kw["input"] == "Reply with the word ok."
    assert "CLAUDE_CODE_EFFORT_LEVEL" not in kw["env"] and "ANTHROPIC_MODEL" not in kw["env"]
    assert kw["env"]["KEEP_ME"] == "1"


def test_dry_run_prints_the_claude_command(tmp_path, capsys, monkeypatch):
    fake = Fake(monkeypatch)
    assert engine.run(invocation(tmp_path), usage_path=tmp_path / "u.jsonl", dry_run=True) is None
    out = capsys.readouterr().out
    assert out.startswith("claude -p ") and "--no-session-persistence" in out and fake.calls == []


# --- success --------------------------------------------------------------------------------------------------

def test_success_from_real_stream(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch)
    assert res.failure is None and res.text == "ok" and res.session_id == SID
    # input = input 2 + cache creation 577 + cache read 0; output 4; no thinking
    assert res.tokens == engine.Tokens(input=579, cached=0, output=4, reasoning=0)
    assert res.rate_limit["unifiedWindows"]["five_hour"] == {"utilization": 0.3, "resetsAt": 1797627000, "status": "allowed"}
    assert res.rate_limit["unifiedWindows"]["seven_day"]["utilization"] == 0.36


def test_tokens_cached_and_reasoning(tmp_path, monkeypatch):
    evs = events()
    for e in evs:
        if e["type"] == "result":
            e["usage"].update(input_tokens=10, cache_creation_input_tokens=20, cache_read_input_tokens=300,
                              output_tokens=50, output_tokens_details={"thinking_tokens": 40})
    res, _ = run(tmp_path, monkeypatch, dump(evs))
    assert res.tokens == engine.Tokens(input=330, cached=300, output=50, reasoning=40)


def test_missing_rate_limit_event_is_allowed(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch, dump([e for e in events() if e["type"] != "rate_limit_event"]))
    assert res.failure is None and res.rate_limit is None


def test_success_is_written_to_usage_and_store(tmp_path, monkeypatch):
    run(tmp_path, monkeypatch)
    rec = json.loads((tmp_path / "usage.jsonl").read_text().splitlines()[0])
    assert rec["session_id"] == SID and rec["input_tokens"] == 579 and rec["failure"] is None and rec["input_hash"]
    assert engine.load_answer(tmp_path / "usage.jsonl", SID) == "ok"


# --- failures -------------------------------------------------------------------------------------------------

def test_is_error_with_subtype_success_is_a_failure(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch, with_result(is_error=True, subtype="success", result="Something broke"))
    assert res.text is None and (res.failure.kind, res.failure.message) == ("other", "Something broke")
    assert not (tmp_path / ".answers").exists()


def test_unknown_effort_warning_is_a_failure_of_kind_other(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch, stderr=UNKNOWN_EFFORT_STDERR)
    assert res.text is None and res.failure.kind == "other" and "Unknown --effort" in res.failure.message


@pytest.mark.parametrize("text,reset", [
    ("You've hit your session limit · resets 3:30pm (Europe/Berlin)", "3:30pm (Europe/Berlin)"),
    ("You've hit your weekly limit · resets Dec 21, 9am", "Dec 21, 9am"),
    ("You've hit your Opus limit · resets 5pm", "5pm"),
    ("You've hit your limit · resets 5pm", "5pm"),
    ("You've hit your session limit", None),
])
def test_limit_hit_is_usage_limit(tmp_path, monkeypatch, text, reset):
    res, _ = run(tmp_path, monkeypatch, limit_hit(text), code=1)
    assert res.text is None and (res.failure.kind, res.failure.reset_at) == ("usage_limit", reset)


@pytest.mark.parametrize("text", [
    "API Error: 529 Overloaded", "API Error: 503 Service Unavailable", "Overloaded", "API Error: 500 Internal server error",
    "API Error: Unable to connect to API (ECONNREFUSED)", "Request timed out", "fetch failed",
])
def test_overload_and_network_are_network(tmp_path, monkeypatch, text):
    res, _ = run(tmp_path, monkeypatch, with_result(is_error=True, result=text), code=1)
    assert res.failure.kind == "network"


@pytest.mark.parametrize("text", [
    "API Error: 400 invalid request: max_tokens 550 > 512",
    "Check your network settings page for details",
    "Invalid model: 500",
])
def test_lookalikes_of_network_failures_are_other(tmp_path, monkeypatch, text):
    res, _ = run(tmp_path, monkeypatch, with_result(is_error=True, result=text), code=1)
    assert res.failure.kind == "other"


def test_api_error_status_5xx_is_network_but_bool_is_not(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch, with_result(is_error=True, result="boom", api_error_status=502), code=1)
    assert res.failure.kind == "network"
    res, _ = run(tmp_path, monkeypatch, with_result(is_error=True, result="boom", api_error_status=True), code=1)
    assert res.failure.kind == "other"


def test_limit_refusal_wins_over_unknown_effort_warning(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch, limit_hit("You've hit your session limit · resets 5pm"), stderr=UNKNOWN_EFFORT_STDERR, code=1)
    assert res.failure.kind == "usage_limit"


def test_several_rate_limit_events_use_the_last(tmp_path, monkeypatch):
    evs = events()
    first = next(e for e in evs if e["type"] == "rate_limit_event")
    last = json.loads(json.dumps(first))
    last["rate_limit_info"]["unifiedWindows"]["five_hour"]["utilization"] = 0.9
    evs.insert(evs.index(first) + 1, last)
    res, _ = run(tmp_path, monkeypatch, dump(evs))
    assert res.failure is None and res.rate_limit["unifiedWindows"]["five_hour"]["utilization"] == 0.9


def test_reset_time_excludes_the_rest_of_the_message(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch, limit_hit("You've hit your session limit · resets 5pm · upgrade to Max"), code=1)
    assert res.failure.reset_at == "5pm"


def test_other_error_is_other(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch, with_result(is_error=True, result="Invalid model: nope"), code=1)
    assert res.failure.kind == "other"


def test_timeout_is_network(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch, exc=subprocess.TimeoutExpired(["claude"], 1, output=b"", stderr=None))
    assert res.failure.kind == "network" and res.exit_code == -1


def test_nonzero_exit_without_stream_is_classified_from_stderr(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch, stdout="", stderr="Error: ECONNRESET", code=1)
    assert res.failure.kind == "network"
    res, _ = run(tmp_path, monkeypatch, stdout="", stderr="boom", code=1)
    assert res.failure.kind == "other"


def test_nonzero_exit_with_a_good_result_is_a_failure(tmp_path, monkeypatch):
    res, _ = run(tmp_path, monkeypatch, code=1)
    assert res.text is None and res.failure.kind == "other"


# --- strict shape ---------------------------------------------------------------------------------------------

def drop(kind):
    return dump([e for e in events() if e["type"] != kind])


def edit_result(fn):
    evs = events()
    for e in evs:
        if e["type"] == "result":
            fn(e)
    return dump(evs)


@pytest.mark.parametrize("name,stdout", [
    ("empty", ""),
    ("not json", "hello\n" + OK_STREAM),
    ("json but not an object", "[1]\n" + OK_STREAM),
    ("no result", drop("result")),
    ("two results", OK_STREAM + OK_STREAM),
    ("no init", dump([e for e in events() if e.get("subtype") != "init"])),
    ("result without text", edit_result(lambda e: e.pop("result"))),
    ("result text not a string", edit_result(lambda e: e.update(result=5))),
    ("is_error missing", edit_result(lambda e: e.pop("is_error"))),
    ("no usage", edit_result(lambda e: e.pop("usage"))),
    ("usage field not a number", edit_result(lambda e: e["usage"].update(input_tokens="2"))),
    ("usage field missing", edit_result(lambda e: e["usage"].pop("cache_read_input_tokens"))),
    ("session ids differ", edit_result(lambda e: e.update(session_id="other"))),
    ("rate limit without windows", dump([{**e, "rate_limit_info": {"status": "allowed"}} if e["type"] == "rate_limit_event" else e
                                         for e in events()])),
])
def test_unexpected_shape_is_a_failure_not_a_guess(tmp_path, monkeypatch, name, stdout):
    res, _ = run(tmp_path, monkeypatch, stdout)
    assert res.text is None and res.failure.kind == "other" and "unexpected" in res.failure.message.lower()
    assert not (tmp_path / ".answers").exists()


def test_limits_reading_is_not_implemented_yet():
    with pytest.raises(NotImplementedError):
        engine.read_limits("claude", engine.BEFORE_CALL)
