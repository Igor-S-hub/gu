import json
import os
import subprocess

import pytest

from gu_pipeline import card, engine, runner

from test_chronicler import NEW, chs, git, no_real_codex, read, repo  # noqa: F401
from test_engine_runner import rollout_lines, write_rollout
from test_run_loop import FakeTime, commits, good_answer

FUTURE = "2999-01-01T00:00:00+00:00"


def usage_rec(sid, step, ts=FUTURE, failure=None, **extra):
    return {"ts": ts, "step": step, "session_id": sid, "failure": failure, **extra}


def put_usage(root, *recs):
    with open(root / "usage.jsonl", "a", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")


def record_flow(root, cfg, *answers):
    """Run the unit with a fake engine and undo the commit: returns every invocation made."""
    answers, stdins = list(answers), []

    def call(inv, usage_path, extra=None):
        stdins.append(inv)
        return engine.Result(answers.pop(0), "x", engine.Tokens(), 0, 1)
    runner.run(cfg, chs(), root, call=call)
    git(root, "reset", "-q", "--hard", "HEAD~1")
    return stdins


def never(inv, usage_path, extra=None):
    raise AssertionError(f"engine called for {inv.step}")


def seed(root, sessions, sid, inv, answer, role="role", **kw):
    """What a finished engine call leaves behind: a rollout and a usage record."""
    write_rollout(sessions, sid, rollout_lines(inv.stdin, answer, role=role))
    put_usage(root, usage_rec(sid, inv.step, **{"batch": [1], "model": inv.model, "effort": inv.effort, **kw}))


def seed_unit(root, sessions, invs, answers, **kw):
    for i, (inv, answer) in enumerate(zip(invs, answers)):
        seed(root, sessions, f"old-{inv.step}-{i}", inv, answer, **kw)


def test_finished_steps_of_an_uncommitted_pachka_are_replayed_without_engine_or_usage_record(repo, capsys, tmp_path):
    root, cfg = repo
    answers = [good_answer(chs()), NEW]
    invs = record_flow(root, cfg, *answers)
    sessions = tmp_path / "sessions"
    seed_unit(root, sessions, invs, answers)
    before = (root / "usage.jsonl").read_text()
    def no_limits():
        raise AssertionError("gate ran for a replayed call")
    assert runner.run(cfg, chs(), root, call=never, limits=no_limits, sessions_dir=sessions) == 1
    assert len(commits(root)) == 2 and "Чжэна" in read(root, card.PLOT_FILE)
    assert (root / "usage.jsonl").read_text() == before
    out = capsys.readouterr().out
    assert "replayed" in out and "old-translator-0" in out and "old-chronicler-1" in out


def test_the_same_session_is_replayed_once_so_a_retry_reaches_the_engine(repo, tmp_path):
    root, cfg = repo
    invs = record_flow(root, cfg, good_answer(chs()), NEW)
    sessions = tmp_path / "sessions"
    seed_unit(root, sessions, invs, [good_answer(chs()), "not in the form"])
    seen = []

    def call(inv, usage_path, extra=None):
        seen.append(inv.step)
        return engine.Result(NEW, "new", engine.Tokens(), 0, 1)
    runner.run(cfg, chs(), root, call=call, sessions_dir=sessions)
    assert seen == ["chronicler"]  # translator and the first chronicler answer replayed, the retry is real


@pytest.mark.parametrize("what", ["flagged", "failed", "probe", "old", "other_prompt", "other_batch", "no_rollout",
                                  "no_task_complete", "other_model", "other_effort", "other_role", "no_role",
                                  "record_without_model"])
def test_unfit_sessions_are_not_replayed(repo, tmp_path, what):
    root, cfg = repo
    inv = record_flow(root, cfg, good_answer(chs()), NEW)[0]
    sessions = tmp_path / "sessions"
    kw, lines = {}, rollout_lines(inv.stdin, good_answer(chs()), role="role")
    if what == "flagged":
        (root / "flags.jsonl").write_text(json.dumps({"session_id": "old-translator-0"}) + "\n")
    elif what == "failed":
        kw["failure"] = "usage_limit"
    elif what == "probe":
        kw["probe"] = True
    elif what == "old":
        kw["ts"] = "2000-01-01T00:00:00+00:00"
    elif what == "other_prompt":
        lines = rollout_lines(inv.stdin + " ", good_answer(chs()), role="role")
    elif what == "other_batch":
        kw["batch"] = [2]
    elif what == "no_task_complete":
        lines = lines[:-1]
    elif what == "other_model":
        kw["model"] = "another"
    elif what == "other_effort":
        kw["effort"] = "high"
    elif what == "other_role":
        lines = rollout_lines(inv.stdin, good_answer(chs()), role="an older role text")
    elif what == "no_role":
        lines = rollout_lines(inv.stdin, good_answer(chs()))
    elif what == "record_without_model":
        kw["model"] = None
    if what != "no_rollout":
        write_rollout(sessions, "old-translator-0", lines)
    put_usage(root, usage_rec("old-translator-0", "translator",
                              **{"batch": [1], "model": inv.model, "effort": inv.effort, **kw}))
    seen = []

    def call(inv, usage_path, extra=None):
        seen.append(inv.step)
        return engine.Result([good_answer(chs()), NEW][len(seen) - 1], "new", engine.Tokens(), 0, 1)
    runner.run(cfg, chs(), root, call=call, sessions_dir=sessions)
    assert seen == ["translator", "chronicler"]


def test_a_role_file_with_other_trailing_whitespace_still_matches(repo, tmp_path):
    root, cfg = repo
    invs = record_flow(root, cfg, good_answer(chs()), NEW)
    sessions = tmp_path / "sessions"
    seed_unit(root, sessions, invs, [good_answer(chs()), NEW])
    (root / "role.md").write_text("role\n\n")  # codex stores the role text without its trailing whitespace
    runner.run(cfg, chs(), root, call=never, sessions_dir=sessions)


def test_a_failed_first_answer_of_this_run_is_not_replayed_by_the_retry(repo, tmp_path):
    root, cfg = repo
    sessions = tmp_path / "sessions"
    answers, seen = [good_answer(chs()), "not in the form", NEW], []

    def call(inv, usage_path, extra=None):  # a real engine call: it leaves a usage record and a rollout
        seen.append(inv.step)
        a = answers.pop(0)
        seed(root, sessions, f"live-{len(seen)}", inv, a)
        return engine.Result(a, f"live-{len(seen)}", engine.Tokens(), 0, 1)
    runner.run(cfg, chs(), root, call=call, sessions_dir=sessions)
    assert seen == ["translator", "chronicler", "chronicler"]


def test_a_code_only_commit_after_the_killed_unit_does_not_stop_its_replay(repo, tmp_path):
    root, cfg = repo
    answers = [good_answer(chs()), NEW]
    invs = record_flow(root, cfg, *answers)
    sessions = tmp_path / "sessions"
    seed_unit(root, sessions, invs, answers, ts="2036-01-01T00:00:00+00:00")  # before the code commit below
    (root / "code.py").write_text("x = 1\n")
    git(root, "add", "code.py")
    subprocess.run(["git", "commit", "-qm", "code"], cwd=root, check=True, capture_output=True,
                   env={**os.environ, "GIT_COMMITTER_DATE": "2037-01-01T00:00:00+00:00"})
    assert runner.run(cfg, chs(), root, call=never, sessions_dir=sessions) == 1


def test_a_unit_restarted_after_a_usage_limit_replays_its_finished_steps(repo, tmp_path):
    root, cfg = repo
    record_flow(root, cfg, good_answer(chs()), NEW)
    sessions = tmp_path / "sessions"
    limit_err = engine.Result(None, "s", engine.Tokens(), 1, 0.1, engine.Failure("usage_limit", "usage limit"))
    answers, seen = [good_answer(chs()), limit_err, NEW], []

    def call(inv, usage_path, extra=None):
        seen.append(inv.step)
        a = answers.pop(0)
        if isinstance(a, str):  # what the engine leaves behind: a rollout and a usage record
            seed(root, sessions, f"live-{len(seen)}", inv, a)
            return engine.Result(a, f"live-{len(seen)}", engine.Tokens(), 0, 1)
        return a
    t = FakeTime()
    runner.run(cfg, chs(), root, call=call, sessions_dir=sessions, sleep=t.sleep, clock=t.clock)
    assert seen == ["translator", "chronicler", "chronicler"]  # the translator is not redone after the restart
    assert len(commits(root)) == 2
