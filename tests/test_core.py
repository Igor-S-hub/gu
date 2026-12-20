"""Ядро per volume (gu-pipeline/13): ranking, the core.txt store, the stable prompt prefix, the `core` command."""

import subprocess

import pytest

from gu_pipeline import __main__ as cli
from gu_pipeline import config, engine, mirror, prompt, runner, termbase
from gu_pipeline.corpus import Chapter
from gu_pipeline.termbase import Termbase
from test_run_loop import repo, fake, no_real_agent  # noqa: F401
from test_termbase import answer_with_terms


def tb(*lines):
    return Termbase([termbase.parse_line(x) for x in lines])


def ch(vol, n, g, *paras):
    return Chapter(vol, n, g, "标题", list(paras), 100)


def test_rank_by_chapters_then_total_then_termbase_order_aliases_count_obsolete_skipped():
    t = tb("方源 | Фан Юань | персонаж | | | 源哥", "春秋蝉 | Цикада | гу", "月光蛊 | Лунный гу | гу",
           "白凝冰 | Бай Нинбин | персонаж", "古月 | Гу Юэ | организация | | | | устаревший")
    chs = [ch(1, 1, 1, "源哥。春秋蝉春秋蝉。古月"), ch(1, 2, 2, "方源。月光蛊。"), ch(1, 3, 3, "春秋蝉。白凝冰"),
           ch(2, 1, 4, "白凝冰白凝冰白凝冰")]
    ranked = termbase.rank_core(t, [c for c in chs if c.volume == 1], 3)
    assert [(e.zh, n, total) for e, n, total in ranked] == [("春秋蝉", 2, 3), ("方源", 2, 2), ("月光蛊", 1, 1)]
    assert termbase.rank_core(t, chs[:3], 0) == []


def test_volume_core_is_stored_once_and_then_read_back_with_current_variant(tmp_path):
    t = tb("方源 | Фан Юань | персонаж", "春秋蝉 | Цикада | гу")
    chs = [ch(1, 1, 1, "方源。"), ch(2, 1, 2, "春秋蝉。")]
    path = tmp_path / termbase.CORE_FILE
    core, text = termbase.volume_core(t, path, chs, 1, 15)
    assert [e.zh for e in core] == ["方源"] and text == "1 | 方源\n"
    path.write_text(text, encoding="utf-8")
    t.entries.append(termbase.parse_line("月光蛊 | Лунный гу | гу"))  # пополнение mid-volume: the ядро stays
    termbase.supersede(t, "方源", "Фан Юань-2")
    core, text = termbase.volume_core(t, path, chs + [ch(1, 2, 3, "月光蛊月光蛊")], 1, 15)
    assert [(e.zh, e.ru) for e in core] == [("方源", "Фан Юань-2")] and text is None
    core, text = termbase.volume_core(t, path, chs, 2, 15)
    assert [e.zh for e in core] == ["春秋蝉"] and text == "1 | 方源\n2 | 春秋蝉\n"


def test_empty_core_is_stored_so_a_later_term_does_not_enter_it(tmp_path):
    t = tb("方源 | Фан Юань | персонаж")
    path = tmp_path / termbase.CORE_FILE
    core, text = termbase.volume_core(t, path, [ch(1, 1, 1, "春秋蝉。")], 1, 15)
    assert core == [] and text == "1 |\n"
    path.write_text(text, encoding="utf-8")
    t.entries.append(termbase.parse_line("春秋蝉 | Цикада | гу"))
    assert termbase.volume_core(t, path, [ch(1, 1, 1, "春秋蝉。")], 1, 15) == ([], None)


def test_pravka_and_retropravka_put_the_core_first():
    t = tb("方源 | Фан Юань | персонаж", "春秋蝉 | Цикада | гу")
    c = ch(1, 1, 1, "春秋蝉。")
    parsed = mirror.ParsedChapter(1, "З", [(1, "Цикада.")])
    head = "S\n\n<glossary>\n方源 — Фан Юань\n春秋蝉 — Цикада\n</glossary>"
    assert prompt.pravka("S", t, c, parsed, [(1, "x")], [t.entries[0]]).startswith(head)
    assert prompt.retropravka("S", t, c, ["Цикада."], "春秋蝉", "Ц", "Ц2", [1], [t.entries[0]]).startswith(head)


def test_bad_core_file_line(tmp_path):
    (tmp_path / "core.txt").write_text("один | 方源\n", encoding="utf-8")
    with pytest.raises(termbase.TermbaseError, match="ядро"):
        termbase.read_core(tmp_path / "core.txt")


def test_core_size_in_config(tmp_path):
    (tmp_path / "role.md").write_text("r")
    (tmp_path / "style.md").write_text("s")
    base = ('batch_hanzi = 3000\nlimit = 98\nlimit_week = 99.9\nstyle = "style.md"\ncard = false\narbiter = false\nterm_check = false\n'
            '[steps.translator]\nengine = "codex"\nmodel = "m"\neffort = "low"\nrole_file = "role.md"\n')
    (tmp_path / "p.toml").write_text(base)
    assert config.load(tmp_path / "p.toml").core_size == 15
    (tmp_path / "p.toml").write_text("core_size = 7\n" + base)
    assert config.load(tmp_path / "p.toml").core_size == 7
    (tmp_path / "p.toml").write_text("core_size = -1\n" + base)
    with pytest.raises(config.ConfigError, match="core_size"):
        config.load(tmp_path / "p.toml")


def test_project_config_sets_core_size():
    assert "core_size" in open("pipeline.toml", encoding="utf-8").read()


def test_every_pachka_of_a_volume_shares_the_prefix_and_core_is_committed_with_the_first(repo):
    root, cfg = repo
    cfg = type(cfg)(100, cfg.style, cfg.steps, 80, 80, term_check=False, core_size=2)  # one глава per пачка
    (root / "termbase.txt").write_text("方源 | Фан Юань | персонаж\n春秋蝉 | Цикада | гу\n月光蛊 | Лунный гу | гу\n"
                                       "白凝冰 | Бай Нинбин | персонаж\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "tb"], cwd=root, check=True)
    chs = [ch(1, 1, 1, "方源。春秋蝉。"), ch(1, 2, 2, "方源。月光蛊。"), ch(1, 3, 3, "方源。春秋蝉。新词。"),
           ch(2, 1, 4, "白凝冰。")]
    seen = []
    # the first пачка adds a term that would win the ranking if the ядро were recomputed
    answers = [answer_with_terms(chs[:1], "<new_terms>\n新词 — Новое — предмет\n</new_terms>\n")] + \
              [answer_with_terms([c], "") for c in chs[1:]]
    runner.run(cfg, chs, root, call=fake(answers, seen))
    prefix = "STYLE-TEXT\n\n<glossary>\n方源 — Фан Юань\n春秋蝉 — Цикада\n"
    assert all(inv.stdin.startswith(prefix) for inv in seen[:3])
    assert "月光蛊 — Лунный гу" in seen[1].stdin and seen[1].stdin.index("月光蛊") >= len(prefix)
    assert seen[3].stdin.startswith("STYLE-TEXT\n\n<glossary>\n白凝冰 — Бай Нинбин\n</glossary>")
    assert (root / "core.txt").read_text(encoding="utf-8") == "1 | 方源\n1 | 春秋蝉\n2 | 白凝冰\n"
    first = subprocess.run(["git", "log", "--reverse", "--format=%H"], cwd=root, capture_output=True,
                           text=True).stdout.split()[2]
    files = subprocess.run(["git", "show", "--name-only", "--format=", first], cwd=root, capture_output=True,
                           text=True).stdout.split()
    assert "core.txt" in files


def test_core_command_prints_russian_veto_list(tmp_path, capsys):
    d = tmp_path / "original" / "volume 1"
    d.mkdir(parents=True)
    (d / "1.md").write_text("## 第一节：春秋蝉\n\n方源笑了。\n", encoding="utf-8")
    (d / "2.md").write_text("## 第二节：月光\n\n方源。\n", encoding="utf-8")
    (tmp_path / "termbase.txt").write_text("方源 | Фан Юань | персонаж | главный герой\n春秋蝉 | Цикада | гу\n",
                                           encoding="utf-8")
    (tmp_path / "role.md").write_text("r")
    (tmp_path / "style.md").write_text("s")
    (tmp_path / "pipeline.toml").write_text(
        'batch_hanzi = 3000\nlimit = 98\nlimit_week = 99.9\nstyle = "style.md"\ncard = false\narbiter = false\nterm_check = false\ncore_size = 5\n'
        '[steps.translator]\nengine = "codex"\nmodel = "m"\neffort = "low"\nrole_file = "role.md"\n')
    assert cli.main(["core", "1", "--root", str(tmp_path), "--config", str(tmp_path / "pipeline.toml"),
                     "--original", str(tmp_path / "original")]) == 0
    out = capsys.readouterr().out
    assert "方源 — Фан Юань — персонаж — главный герой — 2\n" in out
    assert "春秋蝉 — Цикада — гу —  — 1\n" in out
    assert "Ядро тома 1" in out and not (tmp_path / "core.txt").exists()
    (tmp_path / "core.txt").write_text("1 | 春秋蝉\n", encoding="utf-8")
    cli.main(["core", "1", "--root", str(tmp_path), "--config", str(tmp_path / "pipeline.toml"),
              "--original", str(tmp_path / "original")])
    out = capsys.readouterr().out
    assert "春秋蝉" in out and "方源" not in out and "core.txt" in out


def test_engine_names_are_exported_by_the_package_and_accepted_by_core():
    assert set(engine.ENGINES) == {"codex", "claude"}
    for name in engine.ENGINES:
        engine.build_invocation("s", "role.md", "m", "low", "hi", engine=name)
