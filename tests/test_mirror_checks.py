"""Mirror contract and hard checks: a hard check must never give a false positive."""

import pytest

from gu_pipeline import checks, mirror
from gu_pipeline.corpus import Chapter

CH = Chapter(volume=1, number=1, global_number=1, title="纵身亡魔心仍不悔",
             paragraphs=["甲。", "乙。"], hanzi=4)


def answer(body="[1] Раз.\n[2] Два.", title="Название", extra=""):
    return f'<chapter id="0001">\n<title>{title}</title>\n{body}\n{extra}</chapter>\n'


def test_render_numbers_chapters_and_paragraphs():
    assert mirror.render([CH]) == (
        '<chapter id="0001">\n<title>纵身亡魔心仍不悔</title>\n[1] 甲。\n[2] 乙。\n</chapter>\n')


def test_parse_accepts_the_skeleton():
    out = answer(extra="<notes>\n[^1]: Сноска.\n</notes>\n"
                       "<new_terms>\n春秋蝉 — Весенняя Осенняя Цикада — гу — x\n</new_terms>\n"
                       "<term_objections>\n春秋蝉 — почему\n</term_objections>\n")
    [c] = mirror.parse(out)
    assert (c.id, c.title, c.paragraphs) == (1, "Название", [(1, "Раз."), (2, "Два.")])
    assert c.notes == [(1, "Сноска.")]
    assert len(c.new_terms) == 1 and len(c.term_objections) == 1


@pytest.mark.parametrize("bad", [
    "```\n" + answer() + "```",                         # fence around the answer
    answer().replace("</chapter>", ""),                 # unclosed
    answer(body="[1] Раз.\nпродолжение\n[2] Два."),     # stray line inside the body
    answer(extra="<notes>\nпросто текст\n</notes>\n"),   # malformed footnote line
    answer(extra="<foo>\n</foo>\n"),                    # unknown block
    answer(title=""),                                   # empty title
    answer().replace('id="0001"', 'id="1"'),            # id is not NNNN
    "Вот перевод:\n" + answer(),                        # chatter before
])
def test_parse_never_guesses(bad):
    with pytest.raises(mirror.ParseError):
        mirror.parse(bad)


def failures(text, chapters=(CH,)):
    return [f.check for f in checks.hard(mirror.parse(text), list(chapters))]


def test_clean_answer_has_no_failures():
    assert failures(answer()) == []


def test_missing_and_extra_chapters():
    assert failures(answer().replace("0001", "0002")) == ["chapter_missing", "chapter_unexpected"]


def test_paragraph_missing_duplicated_empty():
    assert failures(answer(body="[1] Раз.")) == ["paragraph_missing"]
    assert failures(answer(body="[1] Раз.\n[1] Опять.\n[2] Два.")) == ["paragraph_duplicated"]
    assert failures(answer(body="[1] Раз.\n[2]")) == ["paragraph_empty"]


def test_cjk_in_paragraph_but_not_in_footnote_and_not_cjk_punctuation():
    assert failures(answer(body="[1] Раз 蛊.\n[2] Два.")) == ["cjk_in_paragraph"]
    ok = answer(body="[1] Раз «слово» — да…\n[2] Два.", extra="<notes>\n[^1]: 蛊 значит гу.\n</notes>\n")
    assert failures(ok) == []
    assert failures(answer(body="[1] «Раз»、「два」。\n[2] Два.")) == ["cjk_in_paragraph"]
    assert failures(answer(body="[1] Раз，два！\n[2] Два.")) == ["cjk_in_paragraph"]  # fullwidth forms
    assert failures(answer(body="[1] Раз «слово» — да…\n[2] Два.")) == []


def test_cjk_in_title():
    assert failures(answer(title="Заголовок 蛊")) == ["cjk_in_title"]
    assert failures(answer(title="Заголовок。")) == ["cjk_in_title"]
