import json
import subprocess
from pathlib import Path

import pytest

from gu_pipeline import engine

FIX = Path(__file__).parent / "fixtures" / "claude"
OK_STREAM = (FIX / "stream_ok.jsonl").read_text(encoding="utf-8")
UNKNOWN_EFFORT_STDERR = (FIX / "stderr_unknown_effort.txt").read_text(encoding="utf-8")
SID = "00000000-0000-0000-0000-00000000000s"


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


def test_rate_limit_event_without_windows_is_only_a_warning(tmp_path, monkeypatch, capsys):
    stdout = dump([{**e, "rate_limit_info": {"status": "allowed"}} if e["type"] == "rate_limit_event" else e
                   for e in events()])
    res, _ = run(tmp_path, monkeypatch, stdout)
    assert res.failure is None and res.text == "ok" and res.rate_limit is None
    assert "five_hour/seven_day" in capsys.readouterr().err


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
])
def test_unexpected_shape_is_a_failure_not_a_guess(tmp_path, monkeypatch, name, stdout):
    res, _ = run(tmp_path, monkeypatch, stdout)
    assert res.text is None and res.failure.kind == "other" and "unexpected" in res.failure.message.lower()
    assert not (tmp_path / ".answers").exists()


# --- limits ---------------------------------------------------------------------------------------------------
# Fixtures usage_ok.jsonl / usage_null.jsonl are real `claude -p "/usage"` stream-json output (2.1.352), scrubbed;
# the null one is a real answer where the CLI could not load usage (`rate_limits: null`).
USAGE_OK = (FIX / "usage_ok.jsonl").read_text(encoding="utf-8")
USAGE_NULL = (FIX / "usage_null.jsonl").read_text(encoding="utf-8")
NO_EVENT_STREAM = dump([e for e in events() if e["type"] != "rate_limit_event"])


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


class Cli:
    """Fake claude CLI: answers `/usage` with `usage`, every other call with `stream`; records which were asked."""

    def __init__(self, monkeypatch, usage=USAGE_OK, stream=OK_STREAM, code=0, stderr="", usage_exc=None):
        self.usage, self.stream, self.code, self.stderr, self.usage_exc = usage, stream, code, stderr, usage_exc
        self.asked = []
        self.argvs = []

        def runner(argv, **kw):
            self.argvs.append((argv, kw))
            if "/usage" in argv:
                self.asked.append("usage")
                if self.usage_exc:
                    raise self.usage_exc
                return subprocess.CompletedProcess(argv, self.code, self.usage, self.stderr)
            self.asked.append("call")
            return subprocess.CompletedProcess(argv, 0, self.stream, "")

        monkeypatch.setattr(subprocess, "run", runner)


@pytest.fixture
def clock(monkeypatch):
    from gu_pipeline.engine import _claude
    _claude.forget_limits()
    c = Clock()
    monkeypatch.setattr(_claude, "_now", c)
    yield c
    _claude.forget_limits()


def call(tmp_path):
    return engine.run(invocation(tmp_path), usage_path=tmp_path / "usage.jsonl")


def pct(lim):
    return (lim.primary.used_percent, lim.secondary.used_percent)


def test_usage_is_read_from_the_top_level_report_of_the_assistant_event(monkeypatch, clock):
    Cli(monkeypatch)
    lim = engine.read_limits("claude", engine.BEFORE_CALL)
    assert pct(lim) == (35, 37)
    assert (lim.primary.resets_at, lim.secondary.resets_at) == (1797627000, 1797775200)


def test_usage_command_line_uses_the_isolation_flags_and_never_a_model(monkeypatch, clock):
    cli = Cli(monkeypatch)
    engine.read_limits("claude", engine.BEFORE_CALL)
    (argv, kw), = cli.argvs
    assert argv[:3] == ["claude", "-p", "/usage"]
    assert argv[argv.index("--output-format") + 1] == "stream-json" and "--verbose" in argv
    assert argv[argv.index("--tools") + 1] == "" and argv[argv.index("--setting-sources") + 1] == ""
    assert "--strict-mcp-config" in argv and "--no-session-persistence" in argv
    assert "--model" not in argv and "--effort" not in argv
    assert kw["input"] == ""


def test_usage_with_null_rate_limits_is_unknown(monkeypatch, clock):
    Cli(monkeypatch, usage=USAGE_NULL)
    assert engine.read_limits("claude", engine.BEFORE_CALL) is None


def usage_with(limits):
    evs = [json.loads(l) for l in USAGE_OK.splitlines()]
    for e in evs:
        if e["type"] == "assistant":
            e["usage_report"]["rate_limits"]["limits"] = limits
    return dump(evs)


def test_usage_with_null_limits_is_unknown(monkeypatch, clock):
    Cli(monkeypatch, usage=usage_with(None))
    assert engine.read_limits("claude", engine.BEFORE_CALL) is None


def row(kind, percent=10, resets="2026-12-18T20:50:00+00:00"):
    return {"kind": kind, "group": "g", "percent": percent, "resets_at": resets, "scope": None}


@pytest.mark.parametrize("name,usage", [
    ("no limits at all", usage_with([])),
    ("no weekly row", usage_with([row("session")])),
    ("no session row", usage_with([row("weekly_all")])),
    ("two session rows", usage_with([row("session"), row("session"), row("weekly_all")])),
    ("percent is a string", usage_with([row("session", "10"), row("weekly_all")])),
    ("percent above 100", usage_with([row("session", 101), row("weekly_all")])),
    ("percent is a bool", usage_with([row("session", True), row("weekly_all")])),
    ("resets_at not a date", usage_with([row("session", 1, "tomorrow"), row("weekly_all")])),
    ("resets_at without a zone", usage_with([row("session", 1, "2026-12-18T20:50:00"), row("weekly_all")])),
    ("limits is a dict", usage_with({"kind": "session"})),
    ("no usage_report", dump([e for e in map(json.loads, USAGE_OK.splitlines()) if e["type"] != "assistant"])),
    ("not JSON", "Current session: 35% used\n"),
    ("empty output", ""),
])
def test_usage_with_an_unexpected_shape_is_an_error(monkeypatch, clock, name, usage):
    Cli(monkeypatch, usage=usage)
    with pytest.raises(engine.LimitReadError):
        engine.read_limits("claude", engine.BEFORE_CALL)


def test_usage_text_is_never_parsed(monkeypatch, clock):
    # the human-readable text says 35%/37%, the structured report is absent: an error, not a guess from the text
    evs = [json.loads(l) for l in USAGE_OK.splitlines()]
    for e in evs:
        e.pop("usage_report", None)
    Cli(monkeypatch, usage=dump(evs))
    with pytest.raises(engine.LimitReadError):
        engine.read_limits("claude", engine.BEFORE_CALL)


def test_usage_exit_code_and_missing_binary_are_errors(monkeypatch, clock):
    Cli(monkeypatch, code=1, stderr="not logged in")
    with pytest.raises(engine.LimitReadError, match="not logged in"):
        engine.read_limits("claude", engine.BEFORE_CALL)
    from gu_pipeline.engine import _claude
    _claude.forget_limits()
    Cli(monkeypatch, usage_exc=FileNotFoundError("claude"))
    with pytest.raises(engine.LimitReadError):
        engine.read_limits("claude", engine.BEFORE_CALL)


def test_usage_timeout_is_unknown(monkeypatch, clock):
    Cli(monkeypatch, usage_exc=subprocess.TimeoutExpired("claude", 1))
    assert engine.read_limits("claude", engine.BEFORE_CALL) is None


def test_start_of_run_asks_usage(monkeypatch, clock):
    cli = Cli(monkeypatch)
    engine.read_limits("claude", engine.BEFORE_CALL)
    assert cli.asked == ["usage"]


def test_previous_calls_event_is_used_before_the_next_call_without_usage(monkeypatch, clock, tmp_path):
    cli = Cli(monkeypatch)
    call(tmp_path)
    lim = engine.read_limits("claude", engine.BEFORE_CALL)
    assert cli.asked == ["call"]
    assert pct(lim) == (30, 36) and (lim.primary.resets_at, lim.secondary.resets_at) == (1797627000, 1797775200)


def test_last_call_without_an_event_keeps_the_young_cache_and_asks_no_usage(monkeypatch, clock, tmp_path):
    cli = Cli(monkeypatch)
    call(tmp_path)                                      # has an event, cached
    cli.stream = NO_EVENT_STREAM
    call(tmp_path)                                      # no event: the cache stays
    assert pct(engine.read_limits("claude", engine.BEFORE_CALL)) == (30, 36)
    assert cli.asked == ["call", "call"]


def test_usage_read_after_the_last_call_serves_the_next_before_call_read(monkeypatch, clock, tmp_path):
    cli = Cli(monkeypatch, stream=NO_EVENT_STREAM)
    call(tmp_path)
    engine.read_limits("claude", engine.BEFORE_CALL)
    engine.read_limits("claude", engine.BEFORE_CALL)
    assert cli.asked == ["call", "usage"]


def test_a_call_does_not_invalidate_a_young_cache(monkeypatch, clock, tmp_path):
    cli = Cli(monkeypatch, stream=NO_EVENT_STREAM)
    engine.read_limits("claude", engine.BEFORE_CALL)
    call(tmp_path)
    engine.read_limits("claude", engine.BEFORE_CALL)
    assert cli.asked == ["usage", "call"]


def refused_stream():
    return limit_hit("You've hit your session limit · resets 3pm")


def test_after_a_refusal_waiting_and_the_restart_need_no_usage_request(monkeypatch, clock, tmp_path):
    cli = Cli(monkeypatch, stream=refused_stream())
    assert call(tmp_path).failure.kind == "usage_limit"
    for _ in range(3):                                   # the gate's waiting loop
        engine.read_limits("claude", engine.WAITING)
        clock.now += 300
    engine.read_limits("claude", engine.BEFORE_CALL)     # the unit restart
    assert cli.asked == ["call"]


def test_usage_read_while_waiting_serves_the_restart(monkeypatch, clock, tmp_path):
    cli = Cli(monkeypatch, stream=dump([e for e in map(json.loads, refused_stream().splitlines())
                                        if e["type"] != "rate_limit_event"]))
    call(tmp_path)
    engine.read_limits("claude", engine.WAITING)         # no event, no cache from before: asks
    clock.now += 300
    engine.read_limits("claude", engine.WAITING)         # young: cache
    engine.read_limits("claude", engine.BEFORE_CALL)
    assert cli.asked == ["call", "usage"]


def test_waiting_does_not_ask_usage_within_30_minutes_and_asks_after(monkeypatch, clock):
    cli = Cli(monkeypatch)
    engine.read_limits("claude", engine.WAITING)
    assert cli.asked == ["usage"]
    clock.now += 30 * 60 - 1
    engine.read_limits("claude", engine.WAITING)
    assert cli.asked == ["usage"]
    clock.now += 1
    engine.read_limits("claude", engine.WAITING)
    assert cli.asked == ["usage", "usage"]


def test_age_follows_the_wall_clock_so_a_host_sleep_counts(monkeypatch, clock):
    cli = Cli(monkeypatch)
    engine.read_limits("claude", engine.WAITING)
    clock.now += 8 * 3600                                # suspended: the wall clock jumped
    engine.read_limits("claude", engine.WAITING)
    assert cli.asked == ["usage", "usage"]


def test_waiting_cache_is_the_value_obtained_not_a_fresh_guess(monkeypatch, clock):
    cli = Cli(monkeypatch)
    first = engine.read_limits("claude", engine.WAITING)
    clock.now += 600
    assert engine.read_limits("claude", engine.WAITING) == first


def test_unknown_usage_is_not_asked_again_within_30_minutes_of_the_attempt(monkeypatch, clock):
    cli = Cli(monkeypatch, usage=USAGE_NULL)
    assert engine.read_limits("claude", engine.BEFORE_CALL) is None
    for _ in range(5):                                   # the gate's naps
        clock.now += 300
        assert engine.read_limits("claude", engine.WAITING) is None
    assert cli.asked == ["usage"]
    clock.now += 30 * 60 - 5 * 300
    cli.usage = USAGE_OK
    assert pct(engine.read_limits("claude", engine.WAITING)) == (35, 37)
    assert cli.asked == ["usage", "usage"]


def test_before_call_after_unknown_usage_does_not_ask_again_within_30_minutes(monkeypatch, clock):
    cli = Cli(monkeypatch, usage=USAGE_NULL)
    engine.read_limits("claude", engine.BEFORE_CALL)
    engine.read_limits("claude", engine.BEFORE_CALL)
    assert cli.asked == ["usage"]


def test_timeout_counts_as_an_attempt(monkeypatch, clock):
    cli = Cli(monkeypatch, usage_exc=subprocess.TimeoutExpired("claude", 1))
    engine.read_limits("claude", engine.WAITING)
    clock.now += 300
    assert engine.read_limits("claude", engine.WAITING) is None
    assert cli.asked == ["usage"]


def test_known_value_older_than_30_minutes_survives_a_failed_refresh_and_says_why(monkeypatch, clock):
    cli = Cli(monkeypatch)
    first = engine.read_limits("claude", engine.WAITING)
    assert first.stale is None
    clock.now += 31 * 60
    cli.usage = USAGE_NULL
    lim = engine.read_limits("claude", engine.WAITING)
    assert pct(lim) == (35, 37) and lim.stale == "/usage: rate_limits null"
    clock.now += 300
    lim = engine.read_limits("claude", engine.BEFORE_CALL)          # one rule for every mode, no new attempt
    assert pct(lim) == (35, 37) and lim.stale == "/usage: rate_limits null"
    assert cli.asked == ["usage", "usage"]
    clock.now += 30 * 60
    cli.usage = USAGE_OK
    assert engine.read_limits("claude", engine.WAITING).stale is None
    assert cli.asked == ["usage", "usage", "usage"]


@pytest.mark.parametrize("usage,exc,reason", [
    (USAGE_NULL, None, "rate_limits null"),
    (usage_with(None), None, "limits null"),
    (None, subprocess.TimeoutExpired("claude", 1), "timeout"),
])
def test_stale_reason_names_the_unknown_answer(monkeypatch, clock, usage, exc, reason):
    cli = Cli(monkeypatch)
    engine.read_limits("claude", engine.WAITING)
    clock.now += 31 * 60
    if usage:
        cli.usage = usage
    cli.usage_exc = exc
    assert engine.read_limits("claude", engine.WAITING).stale == f"/usage: {reason}"


def test_a_read_error_leaves_the_old_value_untouched(monkeypatch, clock):
    cli = Cli(monkeypatch)
    first = engine.read_limits("claude", engine.WAITING)
    clock.now += 31 * 60
    cli.usage = "garbage\n"
    lim = engine.read_limits("claude", engine.WAITING)                # the error does not drop the known value
    assert (lim.primary, lim.secondary) == (first.primary, first.secondary)
    assert lim.stale.startswith("/usage: ") and "not JSON" in lim.stale
    clock.now += 300
    again = engine.read_limits("claude", engine.WAITING)               # the attempt is recorded: no new request
    assert again.stale == lim.stale and cli.asked == ["usage", "usage"]


def test_a_read_error_with_no_known_value_propagates(monkeypatch, clock):
    Cli(monkeypatch, usage="garbage\n")
    with pytest.raises(engine.LimitReadError):
        engine.read_limits("claude", engine.WAITING)


def hit_with(monkeypatch, clock, tmp_path, text, windows=None):
    """Known limits from the usage (35%/37%, resets 1797627000 / 1797775200), then a refusal."""
    cli = Cli(monkeypatch, stream=dump([e for e in map(json.loads, limit_hit(text).splitlines())
                                        if e["type"] != "rate_limit_event"]))
    clock.now = 1797600000.0
    engine.read_limits("claude", engine.WAITING)
    if windows:
        from gu_pipeline.engine import _claude
        _claude._known.limits = engine.Limits(*windows)
    assert call(tmp_path).failure.kind == "usage_limit"
    return engine.read_limits("claude", engine.WAITING), cli


@pytest.mark.parametrize("text,full", [
    ("You've hit your session limit · resets 3pm", "primary"),
    ("You've hit your Weekly limit · resets Mon", "secondary"),
    ("You've hit your week limit", "secondary"),
])
def test_a_refusal_marks_the_named_window_full_keeping_its_reset(monkeypatch, clock, tmp_path, text, full):
    lim, _ = hit_with(monkeypatch, clock, tmp_path, text)
    assert (lim.primary.used_percent, lim.secondary.used_percent) == ((100, 37) if full == "primary" else (35, 100))
    assert (lim.primary.resets_at, lim.secondary.resets_at) == (1797627000, 1797775200)


def test_a_refusal_naming_no_window_marks_the_fullest_live_one(monkeypatch, clock, tmp_path):
    lim, _ = hit_with(monkeypatch, clock, tmp_path, "You've hit your limit · resets 3pm")
    assert pct(lim) == (35, 100)


def test_unnamed_refusal_skips_a_window_already_reset(monkeypatch, clock, tmp_path):
    past = engine.Window(90, 1797500000.0)
    lim, _ = hit_with(monkeypatch, clock, tmp_path, "You've hit your limit",
                      (past, engine.Window(10, 1797775200.0)))
    assert (lim.primary, lim.secondary.used_percent) == (past, 100)


def test_refusal_with_nothing_live_changes_nothing(monkeypatch, clock, tmp_path):
    a, b = engine.Window(90, 1797500000.0), engine.Window(10, 1797500001.0)
    lim, _ = hit_with(monkeypatch, clock, tmp_path, "You've hit your limit", (a, b))
    assert (lim.primary, lim.secondary) == (a, b)


def test_refusal_naming_a_window_already_reset_changes_nothing(monkeypatch, clock, tmp_path):
    a, b = engine.Window(90, 1797500000.0), engine.Window(10, 1797775200.0)
    lim, _ = hit_with(monkeypatch, clock, tmp_path, "You've hit your session limit", (a, b))
    assert (lim.primary, lim.secondary) == (a, b)


def test_refusal_with_an_empty_cache_changes_nothing(monkeypatch, clock, tmp_path):
    cli = Cli(monkeypatch, stream=dump([e for e in map(json.loads, refused_stream().splitlines())
                                        if e["type"] != "rate_limit_event"]), usage=USAGE_NULL)
    assert call(tmp_path).failure.kind == "usage_limit"
    assert engine.read_limits("claude", engine.WAITING) is None
    assert cli.asked == ["call", "usage"]


def test_the_marking_goes_on_top_of_the_event_of_the_refused_call(monkeypatch, clock, tmp_path):
    Cli(monkeypatch, stream=refused_stream())          # carries an event: 30% / 36%
    clock.now = 1797600000.0
    assert call(tmp_path).failure.kind == "usage_limit"
    lim = engine.read_limits("claude", engine.WAITING)
    assert pct(lim) == (100, 36) and lim.stale is None


def test_the_marked_value_is_fresh_for_30_minutes(monkeypatch, clock, tmp_path):
    lim, cli = hit_with(monkeypatch, clock, tmp_path, "You've hit your session limit")
    clock.now += 29 * 60
    assert pct(engine.read_limits("claude", engine.WAITING)) == (100, 37)
    assert cli.asked == ["usage", "call"]


def test_an_event_after_a_failed_refresh_replaces_the_stale_value(monkeypatch, clock, tmp_path):
    cli = Cli(monkeypatch)
    engine.read_limits("claude", engine.WAITING)
    clock.now += 31 * 60
    cli.usage = USAGE_NULL
    assert engine.read_limits("claude", engine.WAITING).stale
    call(tmp_path)
    lim = engine.read_limits("claude", engine.WAITING)
    assert pct(lim) == (30, 36) and lim.stale is None


def test_usage_result_with_is_error_is_an_error(monkeypatch, clock):
    evs = [json.loads(l) for l in USAGE_OK.splitlines()]
    for e in evs:
        if e["type"] == "result":
            e.update(is_error=True, result="Not logged in")
    Cli(monkeypatch, usage=dump(evs))
    with pytest.raises(engine.LimitReadError, match="Not logged in"):
        engine.read_limits("claude", engine.BEFORE_CALL)


@pytest.mark.parametrize("bad", [1.5, -0.1, True, "0.3"])
def test_event_utilization_outside_0_1_is_ignored_with_a_warning(tmp_path, monkeypatch, capsys, bad):
    evs = events()
    for e in evs:
        if e["type"] == "rate_limit_event":
            e["rate_limit_info"]["unifiedWindows"]["five_hour"]["utilization"] = bad
    res, _ = run(tmp_path, monkeypatch, dump(evs))
    assert res.failure is None and res.rate_limit is None and "warning" in capsys.readouterr().err


def test_event_utilization_is_a_clean_percent(monkeypatch, clock, tmp_path):
    evs = events()
    for e in evs:
        if e["type"] == "rate_limit_event":
            e["rate_limit_info"]["unifiedWindows"]["five_hour"]["utilization"] = 0.57
    Cli(monkeypatch, stream=dump(evs))
    call(tmp_path)
    assert engine.read_limits("claude", engine.BEFORE_CALL).primary.used_percent == 57


def test_event_of_a_refused_call_is_cached(monkeypatch, clock, tmp_path):
    evs = [json.loads(l) for l in refused_stream().splitlines()]
    for e in evs:
        if e["type"] == "rate_limit_event":
            e["rate_limit_info"]["unifiedWindows"]["five_hour"]["utilization"] = 1.0
    Cli(monkeypatch, stream=dump(evs))
    call(tmp_path)
    assert pct(engine.read_limits("claude", engine.WAITING)) == (100, 36)


def test_usage_request_has_the_child_env_without_overrides(monkeypatch, clock):
    monkeypatch.setenv("ANTHROPIC_MODEL", "x")
    cli = Cli(monkeypatch)
    engine.read_limits("claude", engine.BEFORE_CALL)
    assert "ANTHROPIC_MODEL" not in cli.argvs[0][1]["env"]
