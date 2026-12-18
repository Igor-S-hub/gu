import hashlib
import json
import os
import subprocess

import pytest

from gu_pipeline import card, engine, runner

from test_chronicler import NEW, chs, git, no_real_agent, read, repo  # noqa: F401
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


def seed(root, sid, inv, answer, **kw):
    """What a finished engine call leaves behind: a stored answer and a usage record with input_hash."""
    engine.save_answer(root / "usage.jsonl", sid, answer)
    put_usage(root, usage_rec(sid, inv.step, **{"batch": [1], "engine": inv.engine, "model": inv.model, "effort": inv.effort,
                                                "input_hash": engine.input_hash(inv), **kw}))


def seed_unit(root, invs, answers, **kw):
    for i, (inv, answer) in enumerate(zip(invs, answers)):
        seed(root, f"old-{inv.step}-{i}", inv, answer, **kw)


def test_finished_steps_of_an_uncommitted_pachka_are_replayed_without_engine_or_usage_record(repo, capsys, tmp_path):
    root, cfg = repo
    answers = [good_answer(chs()), NEW]
    invs = record_flow(root, cfg, *answers)
    seed_unit(root, invs, answers)
    before = (root / "usage.jsonl").read_text()
    def no_limits():
        raise AssertionError("gate ran for a replayed call")
    assert runner.run(cfg, chs(), root, call=never, limits=no_limits) == 1
    assert len(commits(root)) == 2 and "Чжэна" in read(root, card.PLOT_FILE)
    assert (root / "usage.jsonl").read_text() == before
    out = capsys.readouterr().out
    assert "replayed" in out and "old-translator-0" in out and "old-chronicler-1" in out


def test_the_same_session_is_replayed_once_so_a_retry_reaches_the_engine(repo, tmp_path):
    root, cfg = repo
    invs = record_flow(root, cfg, good_answer(chs()), NEW)
    seed_unit(root, invs, [good_answer(chs()), "not in the form"])
    seen = []

    def call(inv, usage_path, extra=None):
        seen.append(inv.step)
        return engine.Result(NEW, "new", engine.Tokens(), 0, 1)
    runner.run(cfg, chs(), root, call=call)
    assert seen == ["chronicler"]  # translator and the first chronicler answer replayed, the retry is real


@pytest.mark.parametrize("what", ["flagged", "failed", "probe", "old", "other_input", "other_batch", "no_answer",
                                  "other_model", "other_engine", "record_without_engine", "other_effort", "other_role", "no_hash", "record_without_model"])
def test_unfit_sessions_are_not_replayed(repo, tmp_path, what):
    root, cfg = repo
    inv = record_flow(root, cfg, good_answer(chs()), NEW)[0]
    kw, answer = {}, good_answer(chs())
    if what == "flagged":
        (root / "flags.jsonl").write_text(json.dumps({"session_id": "old-translator-0"}) + "\n")
    elif what == "failed":
        kw["failure"] = "usage_limit"
    elif what == "probe":
        kw["probe"] = True
    elif what == "old":
        kw["ts"] = "2000-01-01T00:00:00+00:00"
    elif what == "other_input":
        kw["input_hash"] = hashlib.sha256(b"role\0" + inv.stdin.encode() + b" ").hexdigest()
    elif what == "other_batch":
        kw["batch"] = [2]
    elif what == "other_model":
        kw["model"] = "another"
    elif what == "other_engine":
        kw["engine"] = "claude"
    elif what == "record_without_engine":
        kw["engine"] = None
    elif what == "other_effort":
        kw["effort"] = "high"
    elif what == "other_role":
        kw["input_hash"] = hashlib.sha256(b"an older role text\0" + inv.stdin.encode()).hexdigest()
    elif what == "no_hash":  # existing history
        kw["input_hash"] = None
    elif what == "record_without_model":
        kw["model"] = None
    seed(root, "old-translator-0", inv, answer, **kw)
    if what == "no_answer":
        (root / ".answers" / "old-translator-0.txt").unlink()
    if what == "no_hash":
        recs = [json.loads(l) for l in (root / "usage.jsonl").read_text().splitlines()]
        for r in recs:
            r.pop("input_hash")
        (root / "usage.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    seen = []

    def call(inv, usage_path, extra=None):
        seen.append(inv.step)
        return engine.Result([good_answer(chs()), NEW][len(seen) - 1], "new", engine.Tokens(), 0, 1)
    runner.run(cfg, chs(), root, call=call)
    assert seen == ["translator", "chronicler"]


def test_a_role_file_with_other_trailing_whitespace_still_matches(repo, tmp_path):
    root, cfg = repo
    invs = record_flow(root, cfg, good_answer(chs()), NEW)
    seed_unit(root, invs, [good_answer(chs()), NEW])
    (root / "role.md").write_text("role\n\n")  # the hash ignores trailing whitespace of the role text
    runner.run(cfg, chs(), root, call=never)


def test_a_failed_first_answer_of_this_run_is_not_replayed_by_the_retry(repo, tmp_path):
    root, cfg = repo
    answers, seen = [good_answer(chs()), "not in the form", NEW], []

    def call(inv, usage_path, extra=None):  # a real engine call: it leaves a usage record and a stored answer
        seen.append(inv.step)
        a = answers.pop(0)
        seed(root, f"live-{len(seen)}", inv, a)
        return engine.Result(a, f"live-{len(seen)}", engine.Tokens(), 0, 1)
    runner.run(cfg, chs(), root, call=call)
    assert seen == ["translator", "chronicler", "chronicler"]


def test_a_code_only_commit_after_the_killed_unit_does_not_stop_its_replay(repo, tmp_path):
    root, cfg = repo
    answers = [good_answer(chs()), NEW]
    invs = record_flow(root, cfg, *answers)
    seed_unit(root, invs, answers, ts="2036-01-01T00:00:00+00:00")  # before the code commit below
    (root / "code.py").write_text("x = 1\n")
    git(root, "add", "code.py")
    subprocess.run(["git", "commit", "-qm", "code"], cwd=root, check=True, capture_output=True,
                   env={**os.environ, "GIT_COMMITTER_DATE": "2037-01-01T00:00:00+00:00"})
    assert runner.run(cfg, chs(), root, call=never) == 1


def test_a_unit_restarted_after_a_usage_limit_replays_its_finished_steps(repo, tmp_path):
    root, cfg = repo
    record_flow(root, cfg, good_answer(chs()), NEW)
    limit_err = engine.Result(None, "s", engine.Tokens(), 1, 0.1, engine.Failure("usage_limit", "usage limit"))
    answers, seen = [good_answer(chs()), limit_err, NEW], []

    def call(inv, usage_path, extra=None):
        seen.append(inv.step)
        a = answers.pop(0)
        if isinstance(a, str):  # what the engine leaves behind: a stored answer and a usage record
            seed(root, f"live-{len(seen)}", inv, a)
            return engine.Result(a, f"live-{len(seen)}", engine.Tokens(), 0, 1)
        return a
    t = FakeTime()
    runner.run(cfg, chs(), root, call=call, sleep=t.sleep, clock=t.clock)
    assert seen == ["translator", "chronicler", "chronicler"]  # the translator is not redone after the restart
    assert len(commits(root)) == 2
