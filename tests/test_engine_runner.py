"""Engine runner pieces, tested on fixture streams (no codex, no tokens)."""

import json
import subprocess

import pytest

from gu_pipeline import engine

OK_STREAM = "\n".join(json.dumps(e, ensure_ascii=False) for e in [
    {"type": "thread.started", "thread_id": "sid-1"},
    {"type": "item.completed", "item": {"type": "error", "message": "warning"}},
    {"type": "turn.started"},
    {"type": "item.completed", "item": {"id": "item_1", "type": "agent_message", "text": "Привет, мир."}},
    {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 60,
                                         "output_tokens": 9, "reasoning_output_tokens": 3}},
]) + "\n"


def failed_stream(message):
    return "\n".join(json.dumps(e) for e in [
        {"type": "thread.started", "thread_id": "sid-2"},
        {"type": "error", "message": message},
        {"type": "turn.failed", "error": {"message": message}},
    ]) + "\n"


def test_parse_events_success():
    text, sid, tokens, error = engine.parse_events("not json\n" + OK_STREAM)
    assert (text, sid, error) == ("Привет, мир.", "sid-1", None)
    assert tokens == engine.Tokens(input=100, cached=60, output=9, reasoning=3)


def test_parse_events_tolerates_odd_events():
    text, sid, _, error = engine.parse_events('{"type":"item.completed"}\n{"type":"turn.failed"}\n')
    assert text is None and sid is None and error == "turn failed"


@pytest.mark.parametrize("message,kind,reset", [
    ("You've hit your usage limit. Try again at 3:14 PM.", "usage_limit", "3:14 PM"),
    ("You've hit your usage limit.", "usage_limit", None),
    ("unexpected status 503 Service Unavailable", "network", None),
    ("error sending request for url", "network", None),
    ("stream disconnected before completion", "network", None),
    ("The 'x' model is not supported", "other", None),
    ("invalid value 5000 for max_bytes", "other", None),
])
def test_classify_failure(message, kind, reset):
    f = engine.classify_failure(message)
    assert (f.kind, f.reset_at) == (kind, reset)


def fake_run(monkeypatch, stdout="", stderr="", code=0, exc=None):
    def runner(argv, **kw):
        if exc:
            raise exc
        return subprocess.CompletedProcess(argv, code, stdout, stderr)
    monkeypatch.setattr(subprocess, "run", runner)


def inv(tmp_path):
    role = tmp_path / "role.md"
    role.write_text("role", encoding="utf-8")
    return engine.build_invocation("переводчик", role, "gpt-x", "low", "msg", tmp_path)


def test_run_success_appends_usage(monkeypatch, tmp_path):
    fake_run(monkeypatch, OK_STREAM)
    usage = tmp_path / "usage.jsonl"
    res = engine.run(inv(tmp_path), usage, extra={"batch": 7})
    assert res.text == "Привет, мир." and res.failure is None
    rec = json.loads(usage.read_text(encoding="utf-8"))
    assert rec["step"] == "переводчик" and rec["model"] == "gpt-x" and rec["effort"] == "low"
    assert (rec["input_tokens"], rec["cached_input_tokens"], rec["output_tokens"],
            rec["reasoning_output_tokens"]) == (100, 60, 9, 3)
    assert rec["exit_code"] == 0 and rec["session_id"] == "sid-1" and rec["batch"] == 7
    assert "duration_s" in rec


def test_run_failures_are_returned_and_recorded(monkeypatch, tmp_path):
    fake_run(monkeypatch, failed_stream("You've hit your usage limit. Try again at 9:00 AM."), code=1)
    usage = tmp_path / "usage.jsonl"
    res = engine.run(inv(tmp_path), usage)
    assert res.text is None and res.failure.kind == "usage_limit" and res.failure.reset_at == "9:00 AM"
    assert json.loads(usage.read_text())["failure"] == "usage_limit"


def test_run_timeout_is_network_failure(monkeypatch, tmp_path):
    fake_run(monkeypatch, exc=subprocess.TimeoutExpired("codex", 1, output=b""))
    res = engine.run(inv(tmp_path), tmp_path / "usage.jsonl", timeout=1)
    assert res.failure.kind == "network"


def test_dry_run_prints_and_does_not_run(monkeypatch, tmp_path, capsys):
    fake_run(monkeypatch, exc=AssertionError("must not run"))
    usage = tmp_path / "usage.jsonl"
    assert engine.run(inv(tmp_path), usage, dry_run=True) is None
    out = capsys.readouterr().out
    assert "codex exec" in out and "--json" in out and "read-only" in out
    assert not usage.exists()


def test_parse_rate_limits_real_response_shape():
    resp = {"id": 2, "result": {"ordinaryUsageAllowed": True, "rateLimits": {
        "limitId": "codex",
        "primary": {"usedPercent": 2, "windowDurationMins": 300, "resetsAt": 1796528152},
        "secondary": {"usedPercent": 0, "windowDurationMins": 10080, "resetsAt": 1796988206},
        "planType": "plus"}, "rateLimitResetCredits": {"availableCount": 1}}}
    lim = engine.parse_rate_limits(resp)
    assert (lim.primary.used_percent, lim.primary.window_mins, lim.primary.resets_at) == (2, 300, 1796528152)
    assert (lim.secondary.used_percent, lim.secondary.window_mins) == (0, 10080)


def test_parse_rate_limits_rejects_unexpected_shape():
    with pytest.raises(engine.LimitReadError):
        engine.parse_rate_limits({"id": 2, "result": {"rateLimits": {"primary": None}}})
