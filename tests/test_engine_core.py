import json

import pytest

from gu_pipeline import engine
from gu_pipeline.engine import core


class FakeModule:
    """Stands in for a private engine module."""
    def __init__(self, result):
        self.result, self.calls = result, []

    def build_argv(self, role_file, model, effort, cwd):
        return ["fake", model, effort, str(role_file)]

    def execute(self, inv, timeout):
        self.calls.append((inv, timeout))
        return self.result


@pytest.fixture
def fake(monkeypatch):
    mod = FakeModule(engine.Result("answer", "sid-1", engine.Tokens(100, 60, 9, 3), 0, 1.234))
    monkeypatch.setitem(core._MODULES, "fake", mod)
    return mod


def inv(tmp_path):
    role = tmp_path / "role.md"
    role.write_text("role", encoding="utf-8")
    return engine.build_invocation("переводчик", role, "gpt-x", "low", "msg", tmp_path, engine="fake")


def test_dispatch_goes_to_the_invocations_engine(fake, tmp_path):
    i = inv(tmp_path)
    assert i.engine == "fake" and i.argv[0] == "fake" and i.role_file == tmp_path / "role.md"
    res = engine.run(i, tmp_path / "usage.jsonl", timeout=7)
    assert res.text == "answer" and fake.calls == [(i, 7)]


def test_unknown_engine_is_an_error(tmp_path):
    with pytest.raises(ValueError):
        engine.build_invocation("s", tmp_path / "r.md", "m", "low", "x", engine="nope")


def test_run_appends_usage_record(fake, tmp_path):
    usage = tmp_path / "usage.jsonl"
    engine.run(inv(tmp_path), usage, extra={"batch": 7})
    rec = json.loads(usage.read_text(encoding="utf-8"))
    assert rec["step"] == "переводчик" and rec["model"] == "gpt-x" and rec["effort"] == "low"
    assert (rec["input_tokens"], rec["cached_input_tokens"], rec["output_tokens"],
            rec["reasoning_output_tokens"]) == (100, 60, 9, 3)
    assert rec["exit_code"] == 0 and rec["session_id"] == "sid-1" and rec["batch"] == 7
    assert rec["duration_s"] == 1.23 and rec["failure"] is None


def test_run_records_failure_kind(fake, tmp_path):
    fake.result = engine.Result(None, "s", engine.Tokens(), 1, 0.1, engine.Failure("usage_limit", "limit"))
    usage = tmp_path / "usage.jsonl"
    assert engine.run(inv(tmp_path), usage).failure.kind == "usage_limit"
    assert json.loads(usage.read_text())["failure"] == "usage_limit"


def test_dry_run_prints_and_does_not_run(fake, tmp_path, capsys):
    usage = tmp_path / "usage.jsonl"
    assert engine.run(inv(tmp_path), usage, dry_run=True) is None
    assert "fake gpt-x low" in capsys.readouterr().out
    assert fake.calls == [] and not usage.exists()


def test_read_limits_dispatches(monkeypatch):
    lim = engine.Limits(engine.Window(1, 300, 2), engine.Window(3, 10080, 4))
    mod = FakeModule(None)
    mod.read_limits = lambda timeout: lim
    monkeypatch.setitem(core._MODULES, "fake", mod)
    assert engine.read_limits(engine="fake") is lim


def rollout_lines(prompt, answer, with_assistant=True, user_parts=1, role=None):
    meta = {"id": "x", **({} if role is None else {"base_instructions": {"text": role}})}
    lines = [{"type": "session_meta", "payload": meta},
             {"type": "response_item", "payload": {"type": "message", "role": "developer",
                                                   "content": [{"type": "input_text", "text": "role"}]}},
             {"type": "response_item", "payload": {"type": "message", "role": "user",
                                                   "content": [{"type": "input_text", "text": prompt}] * user_parts}}]
    if with_assistant:
        lines.append({"type": "response_item", "payload": {"type": "message", "role": "assistant", "phase": "final_answer",
                                                           "content": [{"type": "output_text", "text": answer or ""}]}})
    lines.append({"type": "event_msg", "payload": {"type": "task_complete", "last_agent_message": answer}})
    return lines


def write_rollout(root, sid, lines, day="2026/12/12"):
    d = root / day
    d.mkdir(parents=True, exist_ok=True)
    (d / f"rollout-2026-12-12T00-50-46-{sid}.jsonl").write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n", encoding="utf-8")


def test_read_rollout_returns_prompt_and_final_answer(tmp_path):
    write_rollout(tmp_path, "sid-1", rollout_lines("Привет\n", "<plot>x</plot>"))
    assert engine.read_rollout("sid-1", tmp_path) == ("Привет\n", "<plot>x</plot>")


def test_read_rollout_empty_final_answer_is_an_empty_string(tmp_path):
    write_rollout(tmp_path, "sid-1", rollout_lines("p", None))
    assert engine.read_rollout("sid-1", tmp_path) == ("p", "")


@pytest.mark.parametrize("lines", [
    [{"type": "session_meta", "payload": {}}],  # no prompt, no task_complete
    rollout_lines("p", "a")[:-1],  # killed before task_complete
    rollout_lines("p", None, with_assistant=False),  # null answer and no final message
    rollout_lines("p", "a", user_parts=2),  # more than one prompt part
    rollout_lines("p", "a") + rollout_lines("p2", "b")[2:3],  # a second user message
    [{"type": "response_item", "payload": "odd"}, {"type": "event_msg"}],
])
def test_read_rollout_unexpected_shape_is_none(tmp_path, lines):
    write_rollout(tmp_path, "sid-1", lines)
    assert engine.read_rollout("sid-1", tmp_path) is None


def test_read_rollout_missing_or_broken_file_is_none(tmp_path):
    assert engine.read_rollout("nope", tmp_path) is None
    assert engine.read_rollout("nope", tmp_path / "absent") is None
    assert engine.read_rollout(None, tmp_path) is None
    d = tmp_path / "2026/12/12"
    d.mkdir(parents=True)
    (d / "rollout-t-sid-2.jsonl").write_text("{broken\n")
    assert engine.read_rollout("sid-2", tmp_path) is None
    (d / "rollout-t-sid-3.jsonl").write_bytes(b"\xff\xfe\n")
    assert engine.read_rollout("sid-3", tmp_path) is None


def test_read_session_adds_the_role_text_without_trailing_whitespace_loss(tmp_path):
    write_rollout(tmp_path, "sid-1", rollout_lines("p", "a", role="Role text."))
    assert engine.read_session("sid-1", tmp_path) == ("p", "a", "Role text.")
    assert engine.read_rollout("sid-1", tmp_path) == ("p", "a")


@pytest.mark.parametrize("role", [None, 5])
def test_read_session_role_missing_or_odd_is_none(tmp_path, role):
    lines = rollout_lines("p", "a")
    if role is not None:
        lines[0]["payload"]["base_instructions"] = role
    write_rollout(tmp_path, "sid-1", lines)
    assert engine.read_session("sid-1", tmp_path) == ("p", "a", None)


def test_role_file_text_is_read_from_the_invocation(fake, tmp_path):
    i = inv(tmp_path)
    (tmp_path / "role.md").write_text("Role text.\n\n")
    assert engine.role_text(i) == "Role text."
    (tmp_path / "role.md").unlink()
    assert engine.role_text(i) is None  # unreadable role file
