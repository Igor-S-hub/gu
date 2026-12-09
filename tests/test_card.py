import pytest

from gu_pipeline import card
from gu_pipeline.card import Card, CardError

ROWS = ("# comment\n"
        "方源 | 源哥 | Фан Юань | муж | 1 | Фан Юань говорит ты Чунь Цю; вы — патриарху\n"
        "方正 |  | Фан Чжэн | муж | 2 |\n"
        "白凝冰 | 冰儿, 凝冰 | Бай Нин Бин | жен | 3 | вы\n")


def make(tmp_path, plot="Сюжет.\n", rows=ROWS):
    (tmp_path / "card-plot.txt").write_text(plot, encoding="utf-8")
    (tmp_path / "card-characters.txt").write_text(rows, encoding="utf-8")
    return Card.load(tmp_path)


def test_missing_files_are_an_empty_card(tmp_path):
    c = Card.load(tmp_path)
    assert c.plot == "" and c.rows == [] and c.find("方源") == []


def test_load_reads_plot_and_rows_with_all_fields(tmp_path):
    c = make(tmp_path)
    assert c.plot == "Сюжет."
    r = c.rows[0]
    assert (r.zh, r.aliases, r.ru, r.gender, r.gender_chapter) == ("方源", ("源哥",), "Фан Юань", "муж", 1)
    assert "ты" in r.address and "вы" in r.address


def test_find_matches_names_and_aliases_longest_first_without_single_chars(tmp_path):
    c = make(tmp_path)
    assert [r.zh for r in c.find("他叫凝冰，方源看见了。")] == ["白凝冰", "方源"]
    assert c.find("方，正，源") == []
    tb = Card([card.parse_row("方源哥 | | Фан Юань-гэ | муж | 1 |"), card.parse_row("方源 | | Фан Юань | муж | 1 |")])
    assert [r.zh for r in tb.find("方源哥来了")] == ["方源哥"]


@pytest.mark.parametrize("rows", [
    "方 | | Фан | муж | 1 |\n",                                  # single-char name
    "方源 | 源 | Фан | муж | 1 |\n",                              # single-char alias
    "方源 | | Фан | муж | 1 |\n方源 | | Фан2 | муж | 1 |\n",       # duplicate name
    "方源 | 方正 | Фан | муж | 1 |\n方正 | | Чжэн | муж | 1 |\n",  # alias shared
    "方源 | | Фан | кто-то | 1 |\n",                              # bad gender
    "方源 | | Фан\n",                                              # too few fields
])
def test_load_rejects_bad_tables(tmp_path, rows):
    with pytest.raises(CardError):
        make(tmp_path, rows=rows)


ANSWER = ("<plot>\nНовый сюжет.\nВторая строка.\n</plot>\n<characters>\n"
          "方源 | 源哥 | Фан Юань | муж | 1 | вы — старшим\n"
          "新人 | | Новичок | жен | 5 |\n</characters>\n")


def test_parse_answer_gives_plot_and_rows(tmp_path):
    plot, rows = card.parse_answer(ANSWER)
    assert plot == "Новый сюжет.\nВторая строка." and [r.zh for r in rows] == ["方源", "新人"]
    assert card.parse_answer("<plot>x</plot>\n<characters>\n</characters>") == ("x", [])


@pytest.mark.parametrize("text", [
    "", "   ", "Просто текст", "<plot>\n</plot>\n<characters>\n</characters>",
    "<plot>x</plot>", "<plot>x</plot>\n<characters>\nплохая строка\n</characters>",
    "<plot>x</plot><characters></characters>\nlalala",
])
def test_parse_answer_rejects_empty_or_unparseable(text):
    with pytest.raises(CardError):
        card.parse_answer(text)


def test_apply_replaces_changed_rows_in_place_and_appends_new_ones(tmp_path):
    c = make(tmp_path)
    plot, rows = card.parse_answer(ANSWER)
    new = c.apply(plot, rows)
    assert new.plot == plot
    assert [r.zh for r in new.rows] == ["方源", "方正", "白凝冰", "新人"]
    assert new.rows[0].address == "вы — старшим"
    text = new.characters_text()
    assert text.startswith("# comment\n") and text.index("Новичок") > text.index("Бай Нин Бин")
    assert c.rows[0].address != "вы — старшим"  # the old card is untouched


def test_apply_rejects_rows_that_break_key_uniqueness(tmp_path):
    c = make(tmp_path)
    with pytest.raises(CardError):
        c.apply("x", [card.parse_row("新人 | 方正 | Новичок | жен | 5 |")])


def test_estimate_tokens_is_documented_and_monotonic():
    assert card.estimate_tokens("") == 0
    assert card.estimate_tokens("汉字") == 2          # 1 token per CJK character
    assert card.estimate_tokens("а" * 9) == 3         # 3 other characters per token, rounded up
    assert card.estimate_tokens("а" * 10) == 4


def test_row_with_unknown_gender_and_no_address_round_trips():
    row = card.parse_row("花酒行者 |  | странник Цветов и вина | ? |  |")
    assert card.parse_row(row.line()) == row


def test_row_without_gender_chapter_field_is_accepted():
    assert card.parse_row("花酒行者 |  | странник Цветов и вина | ?").gender == "?"
