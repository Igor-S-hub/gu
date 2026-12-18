import io
import json
import subprocess

import pytest

from gu_pipeline import engine
from gu_pipeline.engine import _codex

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
    text, sid, tokens, error = _codex.parse_events("not json\n" + OK_STREAM)
    assert (text, sid, error) == ("Привет, мир.", "sid-1", None)
    assert tokens == engine.Tokens(input=100, cached=60, output=9, reasoning=3)


def test_parse_events_tolerates_odd_events():
    text, sid, _, error = _codex.parse_events('{"type":"item.completed"}\n{"type":"turn.failed"}\n')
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
    f = _codex.classify_failure(message)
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
    return engine.build_invocation("переводчик", role, "gpt-x", "low", "msg", tmp_path, engine="codex")


def test_execute_success_parses_stream(monkeypatch, tmp_path):
    fake_run(monkeypatch, OK_STREAM)
    res = _codex.execute(inv(tmp_path), 5)
    assert res.text == "Привет, мир." and res.failure is None and res.session_id == "sid-1"
    assert res.tokens == engine.Tokens(100, 60, 9, 3) and res.exit_code == 0


def test_execute_failure_is_classified(monkeypatch, tmp_path):
    fake_run(monkeypatch, failed_stream("You've hit your usage limit. Try again at 9:00 AM."), code=1)
    res = _codex.execute(inv(tmp_path), 5)
    assert res.text is None and res.failure.kind == "usage_limit" and res.failure.reset_at == "9:00 AM"


def test_execute_timeout_is_network_failure(monkeypatch, tmp_path):
    fake_run(monkeypatch, exc=subprocess.TimeoutExpired("codex", 1, output=b""))
    assert _codex.execute(inv(tmp_path), 1).failure.kind == "network"


def test_parse_rate_limits_real_response_shape():
    resp = {"id": 2, "result": {"ordinaryUsageAllowed": True, "rateLimits": {
        "limitId": "codex",
        "primary": {"usedPercent": 2, "windowDurationMins": 300, "resetsAt": 1796528152},
        "secondary": {"usedPercent": 0, "windowDurationMins": 10080, "resetsAt": 1796988206},
        "planType": "plus"}, "rateLimitResetCredits": {"availableCount": 1}}}
    lim = _codex.parse_rate_limits(resp)
    assert (lim.primary.used_percent, lim.primary.resets_at) == (2, 1796528152)
    assert (lim.secondary.used_percent, lim.secondary.resets_at) == (0, 1796988206)


def test_parse_rate_limits_rejects_unexpected_shape():
    with pytest.raises(engine.LimitReadError):
        _codex.parse_rate_limits({"id": 2, "result": {"rateLimits": {"primary": None}}})


@pytest.mark.parametrize("bad", [{"usedPercent": "5", "resetsAt": 1}, {"usedPercent": True, "resetsAt": 1},
                                 {"usedPercent": 5, "resetsAt": "x"}, {"usedPercent": 5, "resetsAt": None},
                                 {"usedPercent": None, "resetsAt": 1}])
def test_parse_rate_limits_rejects_wrongly_typed_fields(bad):
    ok = {"usedPercent": 1, "resetsAt": 2}
    with pytest.raises(engine.LimitReadError):
        _codex.parse_rate_limits({"result": {"rateLimits": {"primary": bad, "secondary": ok}}})


class FakeProc:
    def __init__(self, lines):
        self.stdin, self.stdout = io.StringIO(), iter(lines)

    def kill(self):
        pass

    def wait(self):
        pass


def _popen(monkeypatch, lines):
    monkeypatch.setattr(_codex.subprocess, "Popen", lambda *a, **k: FakeProc(lines))


def test_read_limits_closed_without_answer_or_timeout_is_unknown(monkeypatch):
    _popen(monkeypatch, [json.dumps({"id": 1, "result": {}}) + "\n"])
    assert _codex.read_limits("waiting", 1) is None


def test_read_limits_jsonrpc_error_is_unknown(monkeypatch):
    _popen(monkeypatch, [json.dumps({"id": 2, "error": {"message": "unauthorized"}}) + "\n"])
    assert _codex.read_limits("before_call", 1) is None


def test_read_limits_malformed_response_is_an_error(monkeypatch):
    _popen(monkeypatch, [json.dumps({"id": 2, "result": {"rateLimits": {"primary": None}}}) + "\n"])
    with pytest.raises(engine.LimitReadError):
        _codex.read_limits("waiting", 1)


def test_read_limits_missing_binary_is_an_error(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("codex")
    monkeypatch.setattr(_codex.subprocess, "Popen", boom)
    with pytest.raises(engine.LimitReadError):
        _codex.read_limits("waiting", 1)
