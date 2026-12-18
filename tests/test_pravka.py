import json
import subprocess

import pytest

from gu_pipeline import config, engine, runner
from gu_pipeline.config import Config, Step
from gu_pipeline.corpus import Chapter

from test_run_loop import commits, good_answer, read_flags, win

TERM = "春秋蝉 | Весенняя Осенняя Цикада | гу\n"


def chs():
    return [Chapter(1, 1, 1, "标题", ["春秋蝉。", "乙。", "丙。", "丁。"], 100)]


@pytest.fixture(autouse=True)
def no_real_codex(monkeypatch):
    monkeypatch.setattr(engine, "read_limits", lambda: engine.Limits(win(1), win(1, mins=10080)))


def git(root, *a):
    subprocess.run(["git", *a], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    for f in ("role.md", "pravka.md"):
        (tmp_path / f).write_text("role")
    (tmp_path / "style.md").write_text("STYLE-TEXT")
    (tmp_path / "termbase.txt").write_text(TERM)
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "init")
    steps = {"translator": Step("codex", "m", "medium", tmp_path / "role.md"),
             "pravka": Step("codex", "m2", "low", tmp_path / "pravka.md")}
    return tmp_path, Config(250, tmp_path / "style.md", steps, term_check=True, limit=80, limit_week=80)


def calls(*answers):
    answers, seen = list(answers), []

    def call(inv, usage_path, extra=None):
        seen.append(inv)
        a = answers.pop(0)
        if isinstance(a, engine.Result):
            return a
        return engine.Result(a, f"sid-{len(seen)}", engine.Tokens(1, 0, 1, 0), 0, 1.0)
    return call, seen


def md(root):
    return (root / "translation/ru/volume 1/1.md").read_text(encoding="utf-8")


def test_violation_gets_one_pravka_whose_paragraph_is_substituted(repo):
    root, cfg = repo
    call, seen = calls(good_answer(chs()), "[1] Нашёл Весеннюю Осеннюю Цикаду.\n")
    runner.run(cfg, chs(), root, call=call)
    assert [i.step for i in seen] == ["translator", "pravka"]
    assert "Нашел Весеннюю Осеннюю Цикаду." in md(root) and "Абзац 2." in md(root)
    assert not (root / "flags.jsonl").exists()


def test_pravka_input_has_remarks_neighbours_style_and_glossary(repo):
    root, cfg = repo
    big = [Chapter(1, 1, 1, "标题", ["甲。", "乙。", "丙。", "春秋蝉。", "戊。", "己。"], 100)]
    call, seen = calls(good_answer(big), "[4] Весенняя Осенняя Цикада.\n")
    runner.run(cfg, big, root, call=call)
    msg = seen[1].stdin
    assert msg.startswith("STYLE-TEXT") and "春秋蝉 — Весенняя Осенняя Цикада" in msg
    assert "[4] term_missing" in msg
    for n in (3, 4, 5):
        assert f"[{n}] Абзац {n}." in msg
    assert "Абзац 2." not in msg and "Абзац 6." not in msg
    assert "丙。" in msg and "戊。" in msg and "乙。" not in msg


def test_pravka_is_its_own_step_in_usage_jsonl(repo):
    root, cfg = repo
    steps = []

    def call(inv, usage_path, extra=None):
        steps.append(inv.step)
        text = good_answer(chs()) if len(steps) == 1 else "[1] Весенняя Осенняя Цикада.\n"
        res = engine.Result(text, "s", engine.Tokens(), 0, 1)
        engine.append_usage(usage_path, inv, res, extra)
        return res
    runner.run(cfg, chs(), root, call=call)
    rows = [json.loads(ln) for ln in (root / "usage.jsonl").read_text().splitlines()]
    assert [r["step"] for r in rows] == ["translator", "pravka"]


@pytest.mark.parametrize("answer", [
    "[1] Весенняя Осенняя Цикада.\n[2] Лишнее.\n",   # a paragraph not asked for
    "Вот правка: [1] Весенняя Осенняя Цикада.",      # unparseable
    "[1] Всё ещё без термина.\n",                    # does not fix it
    "[1] Весенняя Осенняя Цикада 蛊.\n",              # CJK
])
def test_bad_answer_is_ignored_and_violation_becomes_flag(repo, answer, capsys):
    root, cfg = repo
    call, _ = calls(good_answer(chs()), answer)
    assert runner.run(cfg, chs(), root, call=call) == 1
    [rec] = read_flags(root)
    assert rec["check"] == "term_missing" and rec["chapter"] == 1 and rec["n"] == 1
    assert "春秋蝉" in rec["excerpt"]
    assert "term_missing" in capsys.readouterr().out
    assert "term_missing" not in md(root) and "春秋蝉" not in md(root) and "蛊" not in md(root)
    assert "Лишнее" not in md(root)


def test_failed_pravka_call_does_not_stop_the_run(repo):
    root, cfg = repo
    fail = engine.Result(None, "s", engine.Tokens(), 1, 0.1, engine.Failure("other", "boom"))
    call, _ = calls(good_answer(chs()), fail)
    assert runner.run(cfg, chs(), root, call=call) == 1
    assert [r["check"] for r in read_flags(root)] == ["term_missing"]
    assert len(commits(root)) == 2


def test_more_than_ten_footnotes_flagged_at_once_without_pravka(repo):
    root, cfg = repo
    (root / "termbase.txt").write_text("")
    git(root, "add", "."), git(root, "commit", "-qm", "empty termbase")
    notes = "<notes>\n" + "".join(f"[^{i}]: n{i}\n" for i in range(1, 12)) + "</notes>\n"
    call, seen = calls(good_answer(chs()).replace("</chapter>", notes + "</chapter>"))
    runner.run(cfg, chs(), root, call=call)
    assert len(seen) == 1
    [rec] = read_flags(root)
    assert rec["check"] == "footnotes_many" and rec["n"] is None
    assert "footnotes_many" not in md(root)


def test_term_check_can_be_switched_off(repo):
    root, cfg = repo
    cfg = Config(cfg.batch_hanzi, cfg.style, cfg.steps, term_check=False, limit=80, limit_week=80)
    call, seen = calls(good_answer(chs()))
    runner.run(cfg, chs(), root, call=call)
    assert len(seen) == 1 and not (root / "flags.jsonl").exists()


def write_cfg(tmp_path, extra="", pravka=True):
    (tmp_path / "style.md").write_text("s")
    (tmp_path / "t.md").write_text("r")
    steps = '[steps.translator]\nengine="codex"\nmodel="m"\neffort="low"\nrole_file="t.md"\n'
    if pravka:
        steps += '[steps.pravka]\nengine="codex"\nmodel="m"\neffort="low"\nrole_file="p.md"\n'
    (tmp_path / "pipeline.toml").write_text(f'batch_hanzi=100\nlimit=98\nlimit_week=99.9\nstyle="style.md"\ncard=false\narbiter=false\n{extra}\n{steps}')
    return tmp_path / "pipeline.toml"


def test_config_term_check_defaults_on_and_needs_a_pravka_role_file(tmp_path):
    with pytest.raises(config.ConfigError, match="role file"):
        config.load(write_cfg(tmp_path))  # p.md missing
    (tmp_path / "p.md").write_text("r")
    assert config.load(write_cfg(tmp_path)).term_check is True
    assert config.load(write_cfg(tmp_path, "term_check = false")).term_check is False
    with pytest.raises(config.ConfigError, match="pravka"):
        config.load(write_cfg(tmp_path, pravka=False))


def test_soft_flags_are_recorded_before_the_commit_so_a_failed_commit_keeps_them(repo):
    root, cfg = repo
    (root / "termbase.txt").write_text("")
    git(root, "add", "."), git(root, "commit", "-qm", "empty termbase")
    hook = root / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    notes = "<notes>\n" + "".join(f"[^{i}]: n{i}\n" for i in range(1, 12)) + "</notes>\n"
    call, _ = calls(good_answer(chs()).replace("</chapter>", notes + "</chapter>"))
    with pytest.raises(runner.HardStop, match="commit"):
        runner.run(cfg, chs(), root, call=call)
    assert "footnotes_many" in [r["check"] for r in read_flags(root)]
