import hashlib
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
    lim = engine.Limits(engine.Window(1, 2), engine.Window(3, 4))
    mod, modes = FakeModule(None), []
    mod.read_limits = lambda mode, timeout: modes.append(mode) or lim
    monkeypatch.setitem(core._MODULES, "fake", mod)
    assert engine.read_limits("fake", engine.BEFORE_CALL) is lim
    assert engine.read_limits("fake", engine.WAITING) is lim
    assert modes == ["before_call", "waiting"]
    with pytest.raises(ValueError):
        engine.read_limits("fake", "sometime")
    with pytest.raises(ValueError):
        engine.read_limits("nope", engine.WAITING)


def test_read_limits_has_no_default_engine_or_mode():
    with pytest.raises(TypeError):
        engine.read_limits()


def test_successful_call_writes_input_hash_and_the_answer_store(fake, tmp_path):
    usage = tmp_path / "usage.jsonl"
    i = inv(tmp_path)
    engine.run(i, usage)
    rec = json.loads(usage.read_text())
    # independent value: sha256("role" + NUL + "msg")
    assert rec["input_hash"] == hashlib.sha256(b"role\x00msg").hexdigest()
    assert engine.load_answer(usage, "sid-1") == "answer"


def test_empty_answer_is_stored_as_empty(fake, tmp_path):
    fake.result = engine.Result("", "sid-1", engine.Tokens(), 0, 1)
    engine.run(inv(tmp_path), tmp_path / "usage.jsonl")
    assert engine.load_answer(tmp_path / "usage.jsonl", "sid-1") == ""


def test_failed_call_writes_no_store_and_no_hash(fake, tmp_path):
    fake.result = engine.Result("partial", "sid-1", engine.Tokens(), 1, 0.1, engine.Failure("other", "boom"))
    usage = tmp_path / "usage.jsonl"
    engine.run(inv(tmp_path), usage)
    assert "input_hash" not in json.loads(usage.read_text())
    assert engine.load_answer(usage, "sid-1") is None


def test_unreadable_role_file_is_an_error_before_the_call(fake, tmp_path):
    i = inv(tmp_path)
    (tmp_path / "role.md").unlink()
    usage = tmp_path / "usage.jsonl"
    with pytest.raises(ValueError):
        engine.run(i, usage)
    assert fake.calls == [] and not usage.exists()


def test_role_file_changed_during_the_call_does_not_change_the_recorded_hash(fake, tmp_path):
    i = inv(tmp_path)
    before = engine.input_hash(i)
    fake.execute = lambda inv_, timeout: (tmp_path / "role.md").write_text("changed") and fake.result
    usage = tmp_path / "usage.jsonl"
    engine.run(i, usage)
    assert json.loads(usage.read_text())["input_hash"] == before


def test_bad_session_id_is_not_saved(tmp_path):
    with pytest.raises(ValueError):
        engine.save_answer(tmp_path / "usage.jsonl", "../x", "a")


def test_dry_run_writes_no_store(fake, tmp_path):
    engine.run(inv(tmp_path), tmp_path / "usage.jsonl", dry_run=True)
    assert not (tmp_path / ".answers").exists()


def test_hash_ignores_trailing_whitespace_of_the_role_text_only(fake, tmp_path):
    i = inv(tmp_path)
    h = engine.input_hash(i)
    (tmp_path / "role.md").write_text("role\n\n ")
    assert engine.input_hash(i) == h
    (tmp_path / "role.md").write_text("role2")
    assert engine.input_hash(i) != h


def test_hash_depends_on_stdin(fake, tmp_path):
    i = inv(tmp_path)
    other = engine.build_invocation("переводчик", tmp_path / "role.md", "gpt-x", "low", "msg ", tmp_path, engine="fake")
    assert engine.input_hash(i) != engine.input_hash(other)


def test_load_answer_missing_or_odd_session_id_is_none(tmp_path):
    usage = tmp_path / "usage.jsonl"
    assert engine.load_answer(usage, "nope") is None
    assert engine.load_answer(usage, None) is None
    assert engine.load_answer(usage, "../x") is None


def test_role_file_text_is_read_from_the_invocation(fake, tmp_path):
    i = inv(tmp_path)
    (tmp_path / "role.md").write_text("Role text.\n\n")
    assert engine.role_text(i) == "Role text."
    (tmp_path / "role.md").unlink()
    assert engine.role_text(i) is None  # unreadable role file
