import json
import subprocess

import pytest

from gu_pipeline import card, engine, runner
from gu_pipeline.config import Config, Step
from gu_pipeline.corpus import Chapter

from test_run_loop import commits, good_answer, read_flags, win

PLOT = "Фан Юань вернулся в клан."
ROWS = ("方源 |  | Фан Юань | муж | 1 | вы — патриарху\n"
        "方正 |  | Фан Чжэн | муж | 1 |\n")
NEW = ("<plot>\nФан Юань встретил Чжэна.\n</plot>\n<characters>\n"
       "方源 |  | Фан Юань | муж | 1 | ты — Чжэну\n新人 |  | Новичок | жен | 1 |\n</characters>\n")


def chs():
    return [Chapter(1, 1, 1, "标题", ["方源来了。", "乙。"], 100)]


@pytest.fixture(autouse=True)
def no_real_codex(monkeypatch):
    monkeypatch.setattr(engine, "read_limits", lambda: engine.Limits(win(1), win(1, mins=10080)))


def git(root, *a):
    return subprocess.run(["git", *a], cwd=root, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    for f in ("role.md", "chron.md", "shrink.md"):
        (tmp_path / f).write_text("role")
    (tmp_path / "style.md").write_text("STYLE-TEXT")
    (tmp_path / card.PLOT_FILE).write_text(PLOT + "\n")
    (tmp_path / card.CHARACTERS_FILE).write_text(ROWS)
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "init")
    steps = {"translator": Step("codex", "m", "medium", tmp_path / "role.md"),
             "chronicler": Step("codex", "m2", "low", tmp_path / "chron.md"),
             "plot_shrink": Step("codex", "m3", "low", tmp_path / "shrink.md")}
    return tmp_path, Config(250, tmp_path / "style.md", steps, term_check=False, plot_limit_tokens=100, limit=80, limit_week=80)


def calls(*answers):
    answers, seen = list(answers), []

    def call(inv, usage_path, extra=None):
        seen.append(inv)
        a = answers.pop(0)
        if isinstance(a, engine.Result):
            return a
        res = engine.Result(a, f"sid-{len(seen)}", engine.Tokens(1, 0, 1, 0), 0, 1.0)
        engine.append_usage(usage_path, inv, res, extra)
        return res
    return call, seen


def read(root, f):
    return (root / f).read_text(encoding="utf-8")


def test_translator_gets_plot_and_only_the_rows_found_in_the_pachka(repo):
    root, cfg = repo
    call, seen = calls(good_answer(chs()), NEW)
    runner.run(cfg, chs(), root, call=call)
    msg = seen[0].stdin
    assert PLOT in msg and "方源 |  | Фан Юань" in msg and "方正" not in msg


def test_chronicler_runs_once_after_translator_with_everything_it_needs(repo):
    root, cfg = repo
    call, seen = calls(good_answer(chs()), NEW)
    runner.run(cfg, chs(), root, call=call)
    assert [i.step for i in seen] == ["translator", "chronicler"]
    msg = seen[1].stdin
    assert "方源来了。" in msg and "Абзац 1." in msg and PLOT in msg and "方源 |  | Фан Юань" in msg
    assert "方正" not in msg


def test_card_is_updated_and_committed_with_the_pachka(repo):
    root, cfg = repo
    call, _ = calls(good_answer(chs()), NEW)
    runner.run(cfg, chs(), root, call=call)
    assert read(root, card.PLOT_FILE) == "Фан Юань встретил Чжэна.\n"
    rows = read(root, card.CHARACTERS_FILE)
    assert "方源 |  | Фан Юань | муж | 1 | ты — Чжэну" in rows and "方正" in rows and "新人" in rows
    assert commits(root) == ["translate: volume 1, glavy 1-1 (#1-1)", "init"]
    files = git(root, "show", "--name-only", "--format=").split()
    assert card.PLOT_FILE in files and card.CHARACTERS_FILE in files
    assert "translation/ru/volume 1/1.md" in git(root, "show", "--name-only", "--format=")
    assert git(root, "status", "--porcelain", "-uno").strip() == ""


def test_unparseable_answer_is_retried_once_then_accepted(repo):
    root, cfg = repo
    call, seen = calls(good_answer(chs()), "не по формату", NEW)
    assert runner.run(cfg, chs(), root, call=call) == 1
    assert [i.step for i in seen] == ["translator", "chronicler", "chronicler"]
    assert "Чжэна" in read(root, card.PLOT_FILE)


@pytest.mark.parametrize("bad", ["", None, "мусор", "<plot></plot><characters></characters>"])
def test_two_bad_answers_stop_the_run_with_nothing_committed(repo, bad):
    root, cfg = repo
    call, seen = calls(good_answer(chs()), bad, bad)
    with pytest.raises(runner.HardStop, match="chronicler"):
        runner.run(cfg, chs(), root, call=call)
    assert len(seen) == 3
    assert commits(root) == ["init"]
    assert not (root / "translation").exists()
    assert read(root, card.PLOT_FILE) == PLOT + "\n" and read(root, card.CHARACTERS_FILE) == ROWS
    assert git(root, "status", "--porcelain", "-uno").strip() == ""


def test_chronicler_engine_failure_is_a_hard_stop(repo):
    root, cfg = repo
    fail = engine.Result(None, "s", engine.Tokens(), 1, 0.1, engine.Failure("other", "boom"))
    call, _ = calls(good_answer(chs()), fail)
    with pytest.raises(runner.HardStop, match="chronicler"):
        runner.run(cfg, chs(), root, call=call)
    assert commits(root) == ["init"]


def long_answer(plot):
    return f"<plot>\n{plot}\n</plot>\n<characters>\n</characters>\n"


def test_over_limit_plot_gets_one_shorten_call_named_with_n(repo):
    root, cfg = repo
    call, seen = calls(good_answer(chs()), long_answer("ж" * 400), "Коротко.")
    runner.run(cfg, chs(), root, call=call)
    assert [i.step for i in seen] == ["translator", "chronicler", "plot_shrink"]
    assert "100" in seen[2].stdin and "ж" * 400 in seen[2].stdin
    assert read(root, card.PLOT_FILE) == "Коротко.\n"
    assert not (root / "flags.jsonl").exists()


def test_still_too_long_after_shortening_becomes_a_flag_and_the_run_continues(repo, capsys):
    root, cfg = repo
    call, seen = calls(good_answer(chs()), long_answer("ж" * 400), "з" * 600)
    assert runner.run(cfg, chs(), root, call=call) == 1
    assert len(seen) == 3
    [rec] = read_flags(root)
    assert rec["check"] == "plot_too_long" and rec["chapter"] == 1
    assert "plot_too_long" in capsys.readouterr().out
    assert read(root, card.PLOT_FILE) == "з" * 600 + "\n"


def test_empty_shorten_answer_keeps_the_long_plot_with_a_flag(repo):
    root, cfg = repo
    call, _ = calls(good_answer(chs()), long_answer("ж" * 400), "  ")
    runner.run(cfg, chs(), root, call=call)
    assert [r["check"] for r in read_flags(root)] == ["plot_too_long"]
    assert read(root, card.PLOT_FILE) == "ж" * 400 + "\n"


def test_chronicler_and_shortening_are_separate_steps_in_usage_jsonl(repo):
    root, cfg = repo
    call, _ = calls(good_answer(chs()), long_answer("ж" * 400), "Коротко.")
    runner.run(cfg, chs(), root, call=call)
    rows = [json.loads(ln) for ln in read(root, "usage.jsonl").splitlines()]
    assert [r["step"] for r in rows] == ["translator", "chronicler", "plot_shrink"]


def test_failed_commit_leaves_the_card_files_untouched(repo):
    root, cfg = repo
    hook = root / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    call, _ = calls(good_answer(chs()), NEW)
    with pytest.raises(runner.HardStop, match="commit"):
        runner.run(cfg, chs(), root, call=call)
    assert read(root, card.PLOT_FILE) == PLOT + "\n" and read(root, card.CHARACTERS_FILE) == ROWS
    assert git(root, "status", "--porcelain", "-uno").strip() == ""


def test_bad_card_table_stops_before_any_call(repo):
    root, cfg = repo
    (root / card.CHARACTERS_FILE).write_text("方 | | Фан | муж | 1 |\n")
    git(root, "add", "."), git(root, "commit", "-qm", "bad card")
    call, seen = calls()
    with pytest.raises(runner.HardStop, match="card"):
        runner.run(cfg, chs(), root, call=call)
    assert seen == []


def test_without_chronicler_step_the_card_is_not_used(repo):
    root, cfg = repo
    cfg = Config(250, cfg.style, {"translator": cfg.steps["translator"]}, term_check=False, limit=80, limit_week=80)
    call, seen = calls(good_answer(chs()))
    runner.run(cfg, chs(), root, call=call)
    assert [i.step for i in seen] == ["translator"] and PLOT not in seen[0].stdin


def test_key_uniqueness_error_keeps_its_text_in_the_stop_reason(repo):
    root, cfg = repo
    clash = "<plot>\nX\n</plot>\n<characters>\n方源 | 方正 | Фан Юань | муж | 1 |\n</characters>\n"
    call, _ = calls(good_answer(chs()), clash, clash)
    with pytest.raises(runner.HardStop) as e:
        runner.run(cfg, chs(), root, call=call)
    assert "方正" in e.value.reason and "used twice" in e.value.reason


def test_chronicler_stop_still_records_the_soft_flags_already_collected(repo):
    root, cfg = repo
    notes = "<notes>\n" + "".join(f"[^{i}]: n{i}\n" for i in range(1, 12)) + "</notes>\n"
    call, _ = calls(good_answer(chs()).replace("</chapter>", notes + "</chapter>"), "мусор", "мусор")
    with pytest.raises(runner.HardStop):
        runner.run(cfg, chs(), root, call=call)
    assert {r["check"] for r in read_flags(root)} >= {"footnotes_many", "chronicler"}
