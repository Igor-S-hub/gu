from gu_pipeline import checks, mirror
from gu_pipeline.corpus import Chapter
from gu_pipeline.termbase import Entry, Termbase

TB = Termbase([
    Entry("春秋蝉", "Весенняя Осенняя Цикада", "гу"),
    Entry("蛊师", "мастер гу", "титул/прозвище", aliases=("蛊修",)),
    Entry("月刃", "Лунный Клинок", "приём", status="устаревший"),
    Entry("方源", "Фан Юань", "персонаж"),
])


def soft(original, translation, notes=(), tb=TB):
    ch = Chapter(1, 1, 1, "标题", original, 10)
    p = mirror.ParsedChapter(1, "T", list(enumerate(translation, 1)), list(notes))
    return [(f.check, f.detail.split(" ")[0]) for f in checks.soft(p, ch, tb)]


def test_other_word_form_is_not_a_violation():
    assert soft(["春秋蝉。", "方源来了。"], ["Нашёл Весеннюю Осеннюю Цикаду.", "Пришёл Фан Юань."]) == []
    assert soft(["方源。"], ["Он увидел Фан Юаня."]) == []


def test_missing_term_is_reported_with_paragraph_number():
    assert soft(["甲。", "春秋蝉。"], ["Раз.", "Нашёл насекомое."]) == [("term_missing", "[2]")]


def test_multiword_needs_the_whole_sequence_in_order():
    assert soft(["春秋蝉。"], ["Цикада весенняя осенняя."]) == [("term_missing", "[1]")]


def test_alias_in_original_counts_as_key():
    assert soft(["蛊修。"], ["Он был магом."]) == [("term_missing", "[1]")]
    assert soft(["蛊修。"], ["Двое мастеров гу."]) == []


def test_term_may_be_in_another_paragraph_of_the_chapter():
    assert soft(["春秋蝉。", "乙。"], ["Раз.", "Весенняя Осенняя Цикада."]) == []


def test_obsolete_variant_is_a_violation_even_without_key_in_original():
    tb = Termbase([*TB.entries, Entry("月刃", "Лунный Серп", "приём")])
    assert soft(["甲。"], ["Он взял Лунный Клинок."], tb=tb) == [("term_obsolete", "[1]")]


def test_obsolete_variant_inside_a_current_term_is_not_a_violation():
    tb = Termbase([Entry("道", "Дао", "прочее", status="устаревший"), Entry("道", "Путь", "прочее"),
                   Entry("大道", "Великое Дао", "прочее")])
    assert soft(["大道。"], ["Постиг Великое Дао."], tb=tb) == []
    assert soft(["大道。"], ["Постиг Великое Дао. Просто Дао."], tb=tb) == [("term_obsolete", "[1]")]


def test_absent_keys_and_obsolete_entries_do_not_demand_their_ru():
    assert soft(["甲。"], ["Ничего."]) == []
    assert soft(["月刃。"], ["Ничего."]) == []


def test_more_than_ten_footnotes_is_a_flag_ten_is_not():
    ten = [(i, "x") for i in range(1, 11)]
    assert soft(["甲。"], ["Раз."], ten) == []
    assert soft(["甲。"], ["Раз."], ten + [(11, "x")]) == [("footnotes_many", "11")]


def test_shorter_key_inside_a_longer_key_does_not_raise_term_missing():
    tb = Termbase([Entry("古月", "Гу Юэ", "организация"), Entry("古月方源", "Гу Юэ Фан Юань", "персонаж")])
    assert soft(["古月方源来了。"], ["Пришёл Гу Юэ Фан Юань."], tb=tb) == []
    assert soft(["古月方源来了。", "古月。"], ["Пришёл Гу Юэ Фан Юань.", "Клан."], tb=tb) == []


def test_term_missing_points_at_every_paragraph_with_the_key():
    assert soft(["春秋蝉。", "乙。", "春秋蝉。"], ["Раз.", "Два.", "Три."]) == [("term_missing", "[1]"), ("term_missing", "[3]")]


def test_remark_details_name_the_variant_to_use():
    tb = Termbase([Entry("月刃", "Лунный Клинок", "приём", status="устаревший"),
                   Entry("月刃", "Лунное Лезвие", "приём"), Entry("春秋蝉", "Весенняя Осенняя Цикада", "гу")])
    ch = Chapter(1, 1, 1, "标题", ["月刃。", "春秋蝉。"], 10)
    p = mirror.ParsedChapter(1, "T", [(1, "Взял Лунный Клинок."), (2, "Нашёл насекомое.")])
    assert {f.detail for f in checks.soft(p, ch, tb)} >= {
        "[1] Лунный Клинок → Лунное Лезвие", "[2] 春秋蝉 — Весенняя Осенняя Цикада"}


def test_obsolete_variant_without_a_current_one_is_a_flag_but_not_a_pravka_remark():
    tb = Termbase([Entry("月刃", "Лунный Клинок", "приём", status="устаревший")])
    ch = Chapter(1, 1, 1, "标题", ["甲。"], 10)
    p = mirror.ParsedChapter(1, "T", [(1, "Он взял Лунный Клинок.")], [])
    [f] = checks.soft(p, ch, tb)
    assert f.check == "term_obsolete" and not f.detail.startswith("[") and "?" not in f.detail


def test_term_missing_names_the_key_found_in_the_paragraph():
    ch = Chapter(1, 1, 1, "标题", ["蛊修。"], 10)
    p = mirror.ParsedChapter(1, "T", [(1, "Он был магом.")])
    assert [f.detail for f in checks.soft(p, ch, TB)] == ["[1] 蛊修 — мастер гу"]
