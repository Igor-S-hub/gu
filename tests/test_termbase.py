"""Термбаза: exact-logic unit tests plus the run loop wiring (fake Engine, throwaway git repo)."""

import json
import subprocess

import pytest

from gu_pipeline import prompt, runner, seed, termbase
from gu_pipeline.corpus import Chapter
from gu_pipeline.termbase import Entry, Termbase
from test_run_loop import repo, fake, chapters, no_real_agent, read_flags  # noqa: F401


def tb(*lines):
    return Termbase([termbase.parse_line(x) for x in lines])


def test_missing_file_is_empty(tmp_path):
    assert Termbase.load(tmp_path / "nope.txt").entries == []


def test_file_roundtrip_with_comments(tmp_path):
    p = tmp_path / "t.txt"
    p.write_text("# comment\n\n方源 | Фан Юань | персонаж | муж. | 1 | 源哥,小源 | действующий\n"
                 "蛊虫 | гу | гу\n", encoding="utf-8")
    t = Termbase.load(p)
    e = t.entries[0]
    assert (e.zh, e.ru, e.first, e.aliases) == ("方源", "Фан Юань", 1, ("源哥", "小源"))
    assert t.entries[1].status == "действующий"
    assert termbase.parse_line(e.line()) == e


def test_old_core_field_is_read_and_dropped_on_rewrite():
    old = "方源 | Фан Юань | персонаж | | | | | core"
    e = termbase.parse_line(old)
    assert e == termbase.parse_line("方源 | Фан Юань | персонаж") and e.line() == "方源 | Фан Юань | персонаж"
    after = Entry(**{**vars(e), "aliases": ("源哥",)})
    assert termbase.replace_line(old + "\n", e, after) == "方源 | Фан Юань | персонаж |  |  | 源哥\n"


def test_bad_line_names_file_and_line(tmp_path):
    p = tmp_path / "t.txt"
    p.write_text("a | b | нет-такого-типа\n", encoding="utf-8")
    with pytest.raises(termbase.TermbaseError, match=r"t\.txt:1"):
        Termbase.load(p)


def test_find_longest_first_no_single_char_and_aliases():
    t = tb("春秋蝉 | Весенне-осенняя цикада | гу", "春秋 | Весна и осень | предмет", "蝉 | цикада | гу",
           "方源 | Фан Юань | персонаж | | | 源哥")
    assert [e.zh for e in t.find("春秋蝉在叫")] == ["春秋蝉"]
    assert [e.zh for e in t.find("春秋来了，蝉")] == ["春秋"]  # single-char key 蝉 never matches
    assert [e.zh for e in t.find("源哥说")] == ["方源"]


def test_glossary_core_first_note_only_when_present_no_metadata():
    t = tb("方源 | Фан Юань | персонаж | | 1 | 源哥 | действующий",
           "春秋蝉 | Цикада | гу | запасная жизнь | 5", "月光蛊 | Лунный гу | гу")
    g = t.glossary("月光蛊 and 春秋蝉 and 方源", [t.entries[0]])
    assert g == "<glossary>\n方源 — Фан Юань\n月光蛊 — Лунный гу\n春秋蝉 — Цикада — запасная жизнь\n</glossary>\n\n"
    assert "персонаж" not in g and "源哥" not in g and "действующий" not in g
    assert Termbase().glossary("春秋蝉") == ""


def test_obsolete_not_offered():
    assert tb("春秋蝉 | Цикада | гу | | | | устаревший").glossary("春秋蝉") == ""


def test_filter_new_terms():
    terms = [("春秋蝉", "Цикада", "гу", "заметка"), ("不在", "нет", "гу", ""), ("蝉", "цикада", "гу", ""),
             ("月光蛊", "Лунный гу", "зверушка", ""), ("月光蛊", "Лунный гу", "гу", "")]
    out = termbase.filter_new_terms(terms, "春秋蝉 月光蛊", 7)
    assert [(e.zh, e.note, e.first) for e in out] == [("春秋蝉", "заметка", 7), ("月光蛊", "", 7)]


def test_merge_first_variant_fixed_and_collision():
    t = tb("方源 | Фан Юань | персонаж")
    cands = [Entry("方源", "Фан Юань-2", "персонаж"), Entry("房远", "Фан Юань", "персонаж"),
             Entry("春秋蝉", "Цикада", "гу")]
    added, coll = termbase.merge(t, cands)
    assert [e.zh for e in added] == ["房远", "春秋蝉"]  # the collision is added and also queued
    assert len(coll) == 1 and "房远" in coll[0][1] and coll[0][2] == "collision"
    assert "房远" in t.keys()
    assert t.entries[0].ru == "Фан Юань"


def test_prompt_glossary_between_style_and_chapters():
    chs = chapters()[:1]
    msg = prompt.translator("STYLE", chs, None, tb("标题 | Заг | предмет"))
    assert msg.index("STYLE") < msg.index("<glossary>") < msg.index('<chapter id="0001">')
    assert "标题 — Заг\n" in msg


def answer_with_terms(chs, extra):
    return "".join(
        f'<chapter id="{c.global_number:04d}">\n<title>З</title>\n'
        + "".join(f"[{i}] А.\n" for i in range(1, len(c.paragraphs) + 1)) + extra + "</chapter>\n"
        for c in chs)


CH = [Chapter(1, 1, 1, "标题", ["春秋蝉。", "乙乙。"], 100)]
TERMS = ("<new_terms>\n春秋蝉 — Цикада — гу — нота\n不在 — нет — гу\n</new_terms>\n"
         "<term_objections>\n春秋蝉 — Весенняя цикада — «春秋» здесь сезоны\n方源 — Фан — не ключ\n</term_objections>\n")


def test_accepted_batch_merges_queues_and_commits_together(repo):
    root, cfg = repo
    runner.run(cfg, CH, root, call=fake([answer_with_terms(CH, TERMS)], []))
    assert (root / "termbase.txt").read_text(encoding="utf-8") == "春秋蝉 | Цикада | гу | нота | 1\n"
    assert termbase.read_queue(root / "arbiter-queue.txt") == [
        (1, "objection", "春秋蝉 — Весенняя цикада — «春秋» здесь сезоны")]
    flags = [json.loads(ln) for ln in (root / "flags.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(f["check"], f["chapter"]) for f in flags] == [("bad_objection_line", 1)]
    files = subprocess.run(["git", "show", "--name-only", "--format=", "HEAD"], cwd=root, capture_output=True,
                           text=True).stdout.split()
    assert {"termbase.txt", "arbiter-queue.txt"} <= set(files)
    assert subprocess.run(["git", "status", "--porcelain", "--", ".", ":!flags.jsonl"], cwd=root, capture_output=True,
                          text=True).stdout == ""


def test_rejected_batch_leaves_termbase_and_queue_untouched(repo):
    root, cfg = repo
    bad = answer_with_terms(CH, TERMS).replace("[2] А.\n", "")  # missing paragraph: hard failure
    with pytest.raises(runner.HardStop):
        runner.run(cfg, CH, root, call=fake([bad], []))
    assert not (root / "termbase.txt").exists() and not (root / "arbiter-queue.txt").exists()


def test_hand_edit_picked_up_next_batch_and_in_prompt(repo):
    root, cfg = repo
    chs = [Chapter(1, 1, 1, "标题", ["春秋蝉。"], 100), Chapter(1, 2, 2, "标题", ["春秋蝉。"], 100)]
    cfg = type(cfg)(100, cfg.style, cfg.steps, 80, 80, term_check=False)  # one глава per пачка
    seen = []
    call = fake([answer_with_terms(chs[:1], ""), answer_with_terms(chs[1:], "")], seen)

    def edit_after_first(inv, usage_path, extra=None):
        res = call(inv, usage_path, extra)
        if len(seen) == 1:
            (root / "termbase.txt").write_text("春秋蝉 | РУЧНОЙ | гу\n", encoding="utf-8")
        return res
    runner.run(cfg, chs, root, call=edit_after_first)
    assert "春秋蝉 — РУЧНОЙ" not in seen[0].stdin and "春秋蝉 — РУЧНОЙ" in seen[1].stdin


def test_load_rejects_shared_keys_and_single_char_keys(tmp_path):
    p = tmp_path / "t.txt"
    p.write_text("方源 | а | персонаж | | | 源哥\n房远 | б | персонаж | | | 源哥\n", encoding="utf-8")
    with pytest.raises(termbase.TermbaseError, match="shared"):
        Termbase.load(p)
    p.write_text("蝉 | цикада | гу\n", encoding="utf-8")
    with pytest.raises(termbase.TermbaseError, match="single-character"):
        Termbase.load(p)
    p.write_text("方源 | а | персонаж | | | 源\n", encoding="utf-8")
    with pytest.raises(termbase.TermbaseError, match="single-character"):
        Termbase.load(p)


def test_read_queue_rejects_short_lines(tmp_path):
    p = tmp_path / "q.txt"
    p.write_text("0001 | objection\n", encoding="utf-8")
    with pytest.raises(termbase.TermbaseError, match="bad queue line"):
        termbase.read_queue(p)


def test_merge_queues_a_suspected_alias_with_its_own_kind():
    t = tb("古月方源 | Гу Юэ Фан Юань | персонаж")
    added, queued = termbase.merge(t, [Entry("古月方", "Гу Юэ Фан Юань", "персонаж"), Entry("房远", "Гу Юэ Фан Юань", "персонаж")])
    assert [e.zh for e in added] == ["古月方", "房远"] and {"古月方", "房远"} <= set(t.keys())
    assert [(z, k) for z, _, k in queued] == [("古月方", "alias"), ("房远", "collision")]
    assert "suspected alias of 古月方源" in queued[0][1]


def test_merge_queues_a_taken_ru_candidate_once():
    t = tb("方源 | Фан Юань | персонаж")
    cand = [Entry("房远", "Фан Юань", "персонаж")]
    _, first = termbase.merge(t, cand)
    added, second = termbase.merge(t, cand)
    assert len(first) == 1 and added == [] and second == []


def test_alias_merged_into_existing_line_in_place(repo):
    root, cfg = repo
    (root / "termbase.txt").write_text("# seed\n方源 | Фан Юань | персонаж\n", encoding="utf-8")
    subprocess.run(["git", "add", "termbase.txt"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "seed"], cwd=root, check=True)
    chs = [Chapter(1, 1, 1, "标题", ["方源儿笑了。", "乙乙。"], 100)]
    extra = "<new_terms>\n方源儿 — алиас: 方源\n不在 — алиас: 方源\n古月 — алиас: 无名\n</new_terms>\n"
    runner.run(cfg, chs, root, call=fake([answer_with_terms(chs, extra)], []))
    assert (root / "termbase.txt").read_text(encoding="utf-8") == "# seed\n方源 | Фан Юань | персонаж |  |  | 方源儿\n"


def test_termbase_stop_still_records_the_soft_flags_already_collected(repo, monkeypatch):
    root, cfg = repo
    (root / "termbase.txt").write_text("方源 | Фан Юань | персонаж\n", encoding="utf-8")
    subprocess.run(["git", "add", "termbase.txt"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "seed"], cwd=root, check=True)

    def broken(*a):
        raise termbase.TermbaseError("line changed on disk")
    monkeypatch.setattr(termbase, "replace_line", broken)
    chs = [Chapter(1, 1, 1, "标题", ["方源儿笑了。", "乙乙。"], 100)]
    notes = "<notes>\n" + "".join(f"[^{i}]: n{i}\n" for i in range(1, 12)) + "</notes>\n"
    extra = notes + "<new_terms>\n方源儿 — алиас: 方源\n</new_terms>\n"
    with pytest.raises(runner.HardStop, match="termbase"):
        runner.run(cfg, chs, root, call=fake([answer_with_terms(chs, extra)], []))
    assert "footnotes_many" in {r["check"] for r in read_flags(root)}


def test_termbase_stop_caused_by_a_translator_answer_records_its_session_id(repo, monkeypatch):
    root, cfg = repo
    (root / "termbase.txt").write_text("方源 | Фан Юань | персонаж\n", encoding="utf-8")
    subprocess.run(["git", "add", "termbase.txt"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "seed"], cwd=root, check=True)

    def broken(*a):
        raise termbase.TermbaseError("line changed on disk")
    monkeypatch.setattr(termbase, "replace_line", broken)
    chs = [Chapter(1, 1, 1, "标题", ["方源儿笑了。", "乙乙。"], 100)]
    extra = "<new_terms>\n方源儿 — алиас: 方源\n</new_terms>\n"
    with pytest.raises(runner.HardStop) as e:
        runner.run(cfg, chs, root, call=fake([answer_with_terms(chs, extra)], []))
    assert e.value.session_id == "sid-1"  # the answer would otherwise be replayed and stop the run again
    assert {r["session_id"] for r in read_flags(root)} == {"sid-1"}


# --- common words ---

def _early_chapters(n):
    return [Chapter(1, i, i, f"t{i}", ["天气好。"], 10) for i in range(1, n + 1)]


def test_merge_queues_a_common_word_at_the_threshold_and_still_adds_it():
    t = tb()
    cand = Entry("天气", "погода", "предмет", first=6)
    added, queued = termbase.merge(t, [cand], termbase.Occurrences(_early_chapters(8), 5))
    assert added == [cand] and "天气" in t.keys()
    assert queued == [("天气", "天气 — погода (common word: in 5 chapters before its first)", "common_word")]


def test_merge_does_not_queue_below_the_threshold_or_without_a_counter():
    cand = lambda: [Entry("天气", "погода", "предмет", first=5)]  # 4 chapters before it
    assert termbase.merge(tb(), cand(), termbase.Occurrences(_early_chapters(8), 5))[1] == []
    assert termbase.merge(tb(), [Entry("天气", "погода", "предмет", first=8)])[1] == []


def test_common_word_that_is_also_a_collision_queues_both():
    t = tb("方源 | погода | персонаж")
    _, queued = termbase.merge(t, [Entry("天气", "погода", "предмет", first=6)], termbase.Occurrences(_early_chapters(8), 5))
    assert [k for _, _, k in queued] == ["collision", "common_word"]


def test_common_words_listing_skips_noted_entries_and_sorts_by_count():
    t = tb("天气 | погода | предмет | | 8", "哈哈 | x | предмет | | 8", "好 | y | предмет | термин только когда z | 8",
           "天气好 | ясно | предмет | | 3")
    got = termbase.common_words(t, _early_chapters(8), 2)
    assert [(e.zh, k) for e, k in got] == [("天气", 7), ("天气好", 2)]


def test_merge_ru_collision_ignores_case_and_yo():
    t = tb("时间长河 | Река времени | гу", "乙 | Ёж | персонаж")
    added, queued = termbase.merge(t, [Entry("时光河", "река Времени", "термин"), Entry("丙", "еж", "персонаж")])
    assert [e.ru for e in added] == ["река Времени", "еж"]  # stored as written
    assert [k for _, _, k in queued] == ["collision", "collision"]

def test_merge_collision_ignores_whitespace_and_punctuation_but_keeps_the_hyphen():
    t = tb("时间长河 | Река времени | гу", "乙乙 | мотылек-нищий | персонаж")
    added, queued = termbase.merge(t, [Entry("丙丙", "Река,  времени!", "термин"), Entry("丁丁", "мотылек нищий", "персонаж"),
                                       Entry("戊戊", "«Мотылек-нищий»", "персонаж"), Entry("己己", "Река,времени", "термин")])
    assert [(zh, k) for zh, _, k in queued] == [("丙丙", "collision"), ("戊戊", "collision"), ("己己", "collision")]
    assert [e.zh for e in added] == ["丙丙", "丁丁", "戊戊", "己己"]


def test_merge_punctuation_only_ru_is_not_a_collision():
    t = tb("乙乙 | «» | персонаж")
    added, queued = termbase.merge(t, [Entry("丙丙", "...", "персонаж")])
    assert [e.zh for e in added] == ["丙丙"] and queued == []


def _zhs(g):
    return [ln.split(" — ")[0] for ln in g.splitlines()[1:-2]]


def test_siblings_gu_of_found_concept():
    t = tb("心意 | сердечная воля | понятие | | 5", "心意蛊 | гу сердечной воли | гу | | 9", "月光蛊 | Лунный гу | гу")
    assert _zhs(t.glossary("心意")) == ["心意", "心意蛊"]
    assert _zhs(t.glossary("心意蛊")) == ["心意蛊", "心意"]


def test_siblings_common_stem_and_core_prefix():
    t = tb("万载玄冰 | глубинный лёд | предмет | | 7", "极寒玄冰 | студёный лёд | предмет | | 9", "玄冰蛊 | гу льда | гу | | 3")
    assert _zhs(t.glossary("万载玄冰")) == ["万载玄冰", "极寒玄冰", "玄冰蛊"]
    assert _zhs(t.glossary("万载玄冰", [t.entries[2]])) == ["玄冰蛊", "万载玄冰", "极寒玄冰"]


def test_siblings_numbered_series():
    t = tb("一角楼主令 | а | предмет", "二角楼主令 | б | предмет", "楼主令 | в | предмет")
    assert _zhs(t.glossary("一角楼主令")) == ["一角楼主令", "二角楼主令", "楼主令"]


def test_generic_shared_part_is_not_a_sibling():
    t = tb("月光蛊 | а | гу", "力量蛊 | б | гу", "仙蛊 | в | гу", "古月家族 | г | организация",
           "白家家族 | д | организация")
    assert _zhs(t.glossary("月光蛊")) == ["月光蛊"]
    assert _zhs(t.glossary("古月家族")) == ["古月家族"]


def test_sibling_caps(monkeypatch):
    t = tb("万载玄冰 | а | предмет | | 100", *(f"{c}玄冰 | б{c} | предмет | | {i}" for i, c in enumerate("甲乙丙丁戊己庚辛", 1)),
           "玄冰蛊 | в | гу")
    assert _zhs(t.glossary("万载玄冰")) == ["万载玄冰", "辛玄冰", "庚玄冰", "己玄冰"]  # nearest by first, 3 per entry
    monkeypatch.setattr(termbase, "SIBLINGS_TOTAL", 2)
    assert len(_zhs(t.glossary("万载玄冰"))) == 3


def test_seed_check_treats_case_yo_and_punctuation_variants_as_one_ru(tmp_path):
    (tmp_path / "c.txt").write_text("")
    (tmp_path / "d.txt").write_text("")
    (tmp_path / "t.txt").write_text("甲甲 | Ёлка, | гу | | 1\n乙乙 | елка | гу | | 1\n")
    errors, _, _ = seed.check(tmp_path / "c.txt", tmp_path / "d.txt", tmp_path / "t.txt", [])
    assert any("shared by 甲甲 and 乙乙" in e for e in errors)


def test_merged_candidate_is_stored_without_yo():
    t = tb("乙乙 | елка | персонаж")
    added, _ = termbase.merge(t, [Entry("丙丙", "Ёж", "персонаж", "лёгкий")])
    assert [(e.ru, e.note) for e in added] == [("Еж", "легкий")]
    assert [e.ru for e in t.entries] == ["елка", "Еж"]


FILE_WITH_YO = ("# Ёлка comment\n\n"
                "甲甲 | Ёлка | гу | чёрный | 1 | 甲乙\n"
                "乙乙 | мотылёк-нищий | гу | | 2 | | устаревший\n"
                "乙乙 | мотылек-нищий | гу | | 2\n"
                "丙丙 | Ёж | гу | | 3 | | устаревший\n"
                "丙丙 | Ёж! | гу | | 3\n"
                "丁丁 | колючка | гу | | 4 | | устаревший\n"
                "丁丁 | иголка | гу | | 4\n"
                "戊戊 | Приём | приём | | 5\n")


def test_migration_folds_yo_keeps_comments_and_order_and_removes_identical_obsolete_entries(tmp_path):
    p = tmp_path / "t.txt"
    p.write_text(FILE_WITH_YO, encoding="utf-8")
    removed = termbase.fold_yo_file(p)
    assert [(e.zh, e.ru, e.status) for e in removed] == [("乙乙", "мотылек-нищий", "устаревший"),
                                                         ("丙丙", "Еж", "устаревший")]
    assert p.read_text(encoding="utf-8") == (
        "# Ёлка comment\n\n"
        "甲甲 | Елка | гу | черный | 1 | 甲乙\n"
        "乙乙 | мотылек-нищий | гу | | 2\n"
        "丙丙 | Еж! | гу | | 3\n"
        "丁丁 | колючка | гу | | 4 | | устаревший\n"
        "丁丁 | иголка | гу | | 4\n"
        "戊戊 | Прием | приём | | 5\n")
    assert termbase.fold_yo_file(p) == []  # idempotent


def test_seed_check_reports_a_bad_termbase_line_instead_of_raising(tmp_path):
    (tmp_path / "c.txt").write_text("")
    (tmp_path / "d.txt").write_text("")
    (tmp_path / "t.txt").write_text("甲甲 | Ёлка | гу | | 1\nbad line\n")
    errors, _, _ = seed.check(tmp_path / "c.txt", tmp_path / "d.txt", tmp_path / "t.txt", [])
    assert any("bad line" in e or "fields" in e for e in errors)


def test_seed_check_keeps_obsolete_entries_that_fold_into_the_current_one(tmp_path):
    (tmp_path / "c.txt").write_text("")
    (tmp_path / "d.txt").write_text("")
    text = ("甲甲 | бамбуковый благородник | гу | | 1 | | устаревший\n"
            "甲甲 | Бамбуковый Благородник | гу | | 1\n")
    (tmp_path / "t.txt").write_text(text)
    seed.check(tmp_path / "c.txt", tmp_path / "d.txt", tmp_path / "t.txt", [])
    assert (tmp_path / "t.txt").read_text() == text


def test_migration_of_a_file_that_ends_empty_stays_empty(tmp_path):
    p = tmp_path / "t.txt"
    p.write_text("")
    assert termbase.fold_yo_file(p) == []
    assert p.read_text() == ""


def test_merge_folds_only_ru_and_note():
    t = tb("乙乙 | елка | персонаж")
    added, _ = termbase.merge(t, [Entry("丙丙", "Ёж", "приём", "лёгкий", 3, ("丁",))])
    assert added == [Entry("丙丙", "Еж", "приём", "легкий", 3, ("丁",))]


def test_fold_yo_cli_reports_removed_entries_or_nothing(tmp_path, capsys):
    from gu_pipeline.__main__ import main
    p = tmp_path / "t.txt"
    p.write_text("乙乙 | мотылёк | гу | | 2 | | устаревший\n乙乙 | мотылек | гу | | 2\n")
    assert main(["fold-yo", "--termbase", str(p)]) == 0
    assert capsys.readouterr().out == "removed: 乙乙 | мотылек | гу |  | 2 |  | устаревший\n"
    assert main(["fold-yo", "--termbase", str(p)]) == 0
    assert capsys.readouterr().out == "nothing removed\n"


def test_seed_check_folds_yo_in_the_termbase_file(tmp_path):
    (tmp_path / "c.txt").write_text("")
    (tmp_path / "d.txt").write_text("")
    (tmp_path / "t.txt").write_text("甲甲 | Ёлка | гу | | 1\n")
    seed.check(tmp_path / "c.txt", tmp_path / "d.txt", tmp_path / "t.txt", [])
    assert (tmp_path / "t.txt").read_text() == "甲甲 | Елка | гу | | 1\n"
