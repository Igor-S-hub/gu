import json

import pytest

from gu_pipeline import config, notes, runner
from gu_pipeline.config import Config, Step
from gu_pipeline.corpus import Chapter

from test_arbiter import answer, calls, chs, git, read, repo, tr, no_real_agent  # noqa: F401
from test_chronicler import read_flags

LOG = "Проверил примечания."


def verdicts(*lines):
    return "<verdicts>\n" + "".join(f"{x}\n" for x in lines) + f"</verdicts>\n<log>\n{LOG}\n</log>\n"


def with_notes(text, defs):
    for gid, lines in defs.items():
        a = text.index(f'<chapter id="{gid:04d}">')
        b = text.index("</chapter>", a)
        text = text[:b] + "<notes>\n" + "".join(f"{x}\n" for x in lines) + "</notes>\n" + text[b:]
    return text


TEXTS = {(1, 1): "Один[^1].", (1, 2): "Два[^2] тут.", (3, 1): "Три[^1]."}


def batches():
    return [with_notes(answer(chs()[:2], TEXTS), {1: ["[^1]: Заметка А", "[^2]: Заметка Б"]}),
            with_notes(answer(chs()[2:], TEXTS), {3: ["[^1]: Заметка В"]})]


def cfg_for(root, notes_on=True, **kw):
    steps = {n: Step("codex", "m", "low", root / "role.md") for n in ("translator", "pravka")}
    if notes_on:
        steps["note_reviewer"] = Step("codex", "mn", "medium", root / "role.md")
    return Config(250, root / "style.md", steps, arbiter_period=3, term_check=False, **kw, limit=80, limit_week=80)


def reviews(seen):
    return [i for i in seen if i.step == "note_reviewer"]


def test_config_switch(tmp_path):
    from test_mechanics_config import card_cfg
    assert not config.load(card_cfg(tmp_path, steps=())).notes_enabled
    a = tmp_path / "a"
    a.mkdir()
    assert config.load(card_cfg(a, steps=("note_reviewer",))).notes_enabled
    b = tmp_path / "b"
    b.mkdir()
    assert not config.load(card_cfg(b, extra="note_review = false\n", steps=("note_reviewer",))).notes_enabled


def test_off_in_config_no_call_no_report(repo):
    call, seen = calls(*batches())
    runner.run(cfg_for(repo, notes_on=False), chs(), repo, call=call)
    assert not reviews(seen) and not (repo / "notes-review").exists()


def test_boundary_sends_notes_with_zh_and_translation_and_keep_changes_nothing(repo):
    call, seen = calls(*batches(), verdicts("1 | keep", "2 | keep", "3 | keep"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    [rev] = reviews(seen)
    assert '<note id="2" chapter="0001" n="2" mark="2">' in rev.stdin
    for s in ("春秋蝉飞。", "Один[^1].", "Заметка А", "Заметка Б", "Заметка В", "STYLE-TEXT"):
        assert s in rev.stdin
    assert "Заметка Б" in tr(repo, 1) and "Заметка В" in tr(repo, 3)
    rep = read(repo, "notes-review/0003.md")
    assert LOG in rep and "Просмотрено до главы: 4" in rep
    assert git(repo, "log", "-1", "--format=%s").startswith("note_reviewer")
    assert git(repo, "show", "--name-only", "--format=").split() == ["notes-review/0003.md"]


def test_verdicts_delete_note_phrase_applied_and_renumbered(repo):
    call, seen = calls(*batches(), verdicts("1 | delete", "2 | note | Заметка Б2", "2 | phrase | Два | Две", "3 | note | Новый текст"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    t1, t3 = tr(repo, 1), tr(repo, 3)
    assert "Один." in t1 and "Заметка А" not in t1
    assert "Две[^1] тут." in t1 and "[^1]: Заметка Б2" in t1 and "[^2]" not in t1  # renumbered
    assert "Три[^1]." in t3 and "[^1]: Новый текст" in t3 and "Заметка В" not in t3
    assert not (repo / "flags.jsonl").exists()
    assert git(repo, "status", "--porcelain", "-uno").strip() == ""
    assert set(git(repo, "show", "--name-only", "--format=").splitlines()) == {
        "notes-review/0003.md", "translation/ru/volume 1/1.md", "translation/ru/volume 1/3.md"}


@pytest.mark.parametrize("action", ["delete", "note | Новая Б"])
def test_phrase_without_exact_match_is_a_flag_and_the_verdict_is_not_applied(repo, action):
    call, _ = calls(*batches(), verdicts(f"2 | {action}", "2 | phrase | Нет такого | Что-то"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    [rec] = read_flags(repo)
    assert rec["check"] == "note_review" and rec["chapter"] == 1 and rec["n"] == 2
    assert "Два[^2] тут." in tr(repo, 1) and "Заметка Б" in tr(repo, 1) and "Новая Б" not in tr(repo, 1)
    rep = read(repo, "notes-review/0003.md")
    assert "вердикт не применён" in rep and "применено вердиктов: 0" in rep


def test_delete_with_phrase_spans_the_mark_and_old_with_yo_matches(repo):
    texts = {(1, 1): "Один[^1].", (1, 2): "Еще два[^2] тут.", (3, 1): "Три[^1]."}
    first = with_notes(answer(chs()[:2], texts), {1: ["[^1]: Заметка А", "[^2]: Заметка Б"]})
    call, _ = calls(first, answer(chs()[2:]), verdicts("2 | delete", "2 | phrase | Ещё два тут | Снова двое здесь"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    t1 = tr(repo, 1)
    assert "Снова двое здесь." in t1 and "Заметка Б" not in t1 and "Один[^1]." in t1
    assert not (repo / "flags.jsonl").exists()
    assert "применено вердиктов: 1" in read(repo, "notes-review/0003.md")


def test_a_phrase_that_drops_a_term_is_rejected_and_flagged():
    from gu_pipeline import termbase
    tb = termbase.Termbase([termbase.parse_line("春秋蝉 | Цикада | гу | | 1")])
    ch = chs()[0]
    text = "## Глава 1. Т\n\nЦикада летит[^1].\n\nАбзац 2.\n\n[^1]: Заметка\n"
    it = {"id": 1, "n": 1, "mark": 1}
    new, _, flags, applied = notes._apply(ch, text, [(it, ("delete", None, ("Цикада летит", "Жук летит")))], tb)
    assert new is None and applied == 0  # the termbase variant rule rejects the verdict before term_missing can arise
    assert [f["check"] for f in flags] == ["note_review"]
    _, _, flags, _ = notes._apply(ch, text, [(it, ("delete", None, None))], tb)
    assert flags == []  # no phrase, no new term finding


def test_hard_check_failure_discards_the_chapter_with_a_flag(repo):
    call, _ = calls(*batches(), verdicts("1 | note | А", "1 | phrase | Один | 一", "3 | delete"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    assert "Один[^1]." in tr(repo, 1) and "一" not in tr(repo, 1)  # глава 1 untouched
    assert "[^1]" not in tr(repo, 3)  # глава 3 still applied
    [rec] = read_flags(repo)
    assert rec["check"] == "note_review" and rec["chapter"] == 1 and rec["n"] is None


def test_only_notes_added_since_the_previous_run_are_sent(repo):
    call, seen = calls(*batches(), verdicts("1 | keep", "2 | keep", "3 | keep"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    more = chs() + [Chapter(1, 5, 5, "t5", ["庚。"], 100), Chapter(1, 6, 6, "t6", ["辛。"], 100)]
    nxt = with_notes(answer(more[4:], {(5, 1): "Пять[^1]."}), {5: ["[^1]: Заметка Д"]})
    call2, seen2 = calls(nxt, verdicts("1 | keep"))
    runner.run(cfg_for(repo), more, repo, call=call2)
    [rev] = reviews(seen2)
    assert "Заметка Д" in rev.stdin and "Заметка А" not in rev.stdin and "Заметка В" not in rev.stdin
    assert "Просмотрено до главы: 6" in read(repo, "notes-review/0006.md")


def test_no_new_notes_writes_report_without_a_call(repo):
    call, seen = calls(answer(chs()[:2]), answer(chs()[2:]))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    assert not reviews(seen) and (repo / "notes-review/0003.md").exists()


def test_usage_jsonl_logs_the_step(repo):
    call, _ = calls(*batches(), verdicts("1 | keep"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    steps = [json.loads(x)["step"] for x in read(repo, "usage.jsonl").splitlines()]
    assert steps.count("note_reviewer") == 1


def test_unparseable_answer_is_retried_once_then_stops(repo):
    call, seen = calls(*batches(), "ерунда", "ещё ерунда")
    with pytest.raises(Exception, match="unparseable"):
        runner.run(cfg_for(repo), chs(), repo, call=call)
    assert len(reviews(seen)) == 2 and not (repo / "notes-review").exists()


def test_parse_rejects_bad_id_duplicates_and_bad_phrase():
    with pytest.raises(notes.NotesError):
        notes.parse_answer(verdicts("9 | keep"), {1})
    with pytest.raises(notes.NotesError):
        notes.parse_answer(verdicts("1 | keep", "1 | delete"), {1})
    with pytest.raises(notes.NotesError):
        notes.parse_answer(verdicts("1 | phrase | a"), {1})
    for lone in (["1 | phrase | a | b"], ["1 | keep", "1 | phrase | a | b"]):
        with pytest.raises(notes.NotesError, match="without delete or note"):
            notes.parse_answer(verdicts(*lone), {1})
    with pytest.raises(notes.NotesError):
        notes.parse_answer(verdicts("1 | delete", "1 | phrase | a | b", "1 | phrase | c | d"), {1})
    with pytest.raises(notes.NotesError):
        notes.parse_answer(verdicts("1 | note | [^2]: текст"), {1})
    assert notes.parse_answer(verdicts("1 | phrase | a | b", "1 | delete"), {1})[0] == {1: ("delete", None, ("a", "b"), [])}


def test_note_added_later_to_an_already_reviewed_chapter_is_sent(repo):
    call, seen = calls(*batches(), verdicts("1 | keep", "2 | keep", "3 | keep"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    p = repo / "translation/ru/volume 1/1.md"
    p.write_text(p.read_text(encoding="utf-8").replace("Один[^1].", "Один[^1][^3].") + "\n[^3]: Поздняя заметка\n",
                 encoding="utf-8")
    git(repo, "commit", "-qam", "retropravka added a note")
    more = chs() + [Chapter(1, 5, 5, "t5", ["庚。"], 100), Chapter(1, 6, 6, "t6", ["辛。"], 100)]
    call2, seen2 = calls(answer(more[4:]), verdicts("1 | keep"))
    runner.run(cfg_for(repo), more, repo, call=call2)
    [rev] = reviews(seen2)
    assert "Поздняя заметка" in rev.stdin and "Заметка А" not in rev.stdin


def test_delete_removes_every_mark_of_the_note(repo):
    texts = {(1, 1): "Один[^1].", (1, 2): "Два[^1]."}
    first = with_notes(answer(chs()[:2], texts), {1: ["[^1]: Общая заметка"]})
    call, seen = calls(first, answer(chs()[2:]), verdicts("1 | delete"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    [rev] = reviews(seen)
    assert rev.stdin.count("Общая заметка") == 1  # one footnote, one <note>, at its first mark
    assert "[^" not in tr(repo, 1) and "Общая заметка" not in tr(repo, 1)


def test_phrase_does_not_match_inside_footnote_marks(repo):
    call, _ = calls(*batches(), verdicts("1 | delete", "1 | phrase | 1 | 9"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    assert "Один[^1]." in tr(repo, 1)
    [rec] = read_flags(repo)
    assert rec["check"] == "note_review" and rec["chapter"] == 1


def test_apply_keeps_the_in_volume_number_in_the_heading():
    ch = Chapter(2, 52, 701, "t", ["春秋蝉飞。"], 100)
    text = "## Глава 52. Заголовок\n\nОдин[^1].\n\n[^1]: Заметка\n"
    new, _, _, _ = notes._apply(ch, text, [({"id": 1, "n": 1, "mark": 1}, ("delete", None, None))], None)
    assert new.startswith("## Глава 52. Заголовок\n")


def _apply_phrase(text, phrase, tb, action="note", note="Н"):
    ch = chs()[0]
    it = {"id": 1, "n": 1, "mark": 1}
    return notes._apply(ch, text, [(it, (action, note, phrase))], tb)


def _tb():
    from gu_pipeline import termbase
    return termbase.Termbase([termbase.parse_line("不甘之心 | сердце горечи | гу | | 1")])


SENT = "## Глава 1. Т\n\nОно звалось сердцем горечи.[^1]\n\nИ снова сердце горечи.\n\n[^1]: Заметка\n"


def test_a_phrase_that_drops_a_termbase_variant_rejects_the_whole_verdict():
    new, lines, flags, applied = _apply_phrase(SENT, ("сердцем горечи", "сердцем несмирения"), _tb())
    assert new is None and applied == 0
    assert [f["check"] for f in flags] == ["note_review"] and "termbase variant" in flags[0]["excerpt"]
    assert "вердикт не применён" in lines[0]
    new, _, flags, applied = _apply_phrase(SENT, ("сердцем горечи", "сердцем несмирения"), _tb(), action="delete")
    assert new is None and applied == 0 and len(flags) == 1


def test_b_a_phrase_outside_the_marked_sentence_is_rejected():
    text = "## Глава 1. Т\n\nПервое слово. Тут метка[^1]. Дальше текст.\n\nАбзац 2.\n\n[^1]: Заметка\n"
    new, lines, flags, applied = _apply_phrase(text, ("Первое слово", "Иное слово"), None)
    assert new is None and applied == 0 and [f["check"] for f in flags] == ["note_review"]
    assert "sentence" in flags[0]["excerpt"] and "вердикт не применён" in lines[0]
    new, _, _, _ = _apply_phrase(text, ("Дальше текст", "Иное"), None, action="delete")
    assert new is None


def test_c_a_phrase_inside_the_marked_sentence_that_keeps_the_variant_is_applied():
    new, _, flags, applied = _apply_phrase(SENT, ("Оно звалось", "Это звалось"), _tb())
    assert applied == 1 and "Это звалось сердцем горечи.[^1]" in new and flags == []


def test_d_delete_with_a_phrase_spanning_the_mark_place_still_works():
    text = "## Глава 1. Т\n\nОдин два[^1] три.\n\nАбзац 2.\n\n[^1]: Заметка\n"
    new, _, flags, applied = _apply_phrase(text, ("два три", "четыре"), None, action="delete")
    assert applied == 1 and "Один четыре." in new and "[^" not in new and flags == []


def test_e_without_a_termbase_only_the_sentence_rule_applies():
    new, _, flags, applied = _apply_phrase(SENT, ("сердцем горечи", "сердцем несмирения"), None)
    assert applied == 1 and "сердцем несмирения.[^1]" in new and flags == []
    text = "## Глава 1. Т\n\nПервое слово. Тут метка[^1].\n\nАбзац 2.\n\n[^1]: Заметка\n"
    new, _, flags, applied = _apply_phrase(text, ("Первое слово", "Иное слово"), None)
    assert new is None and applied == 0 and len(flags) == 1
    assert "phrase outside the sentence with the mark" in flags[0]["excerpt"]


def test_f_a_phrase_that_loses_one_of_two_occurrences_of_a_variant_is_rejected():
    text = "## Глава 1. Т\n\nСердце горечи. Оно звалось сердцем горечи.[^1]\n\nАбзац 2.\n\n[^1]: Заметка\n"
    new, _, flags, applied = _apply_phrase(text, ("сердцем горечи", "сердцем несмирения"), _tb())
    assert new is None and applied == 0 and "termbase variant" in flags[0]["excerpt"]
    new, _, flags, applied = _apply_phrase(text, ("сердцем горечи", "сердца горечи"), _tb())
    assert applied == 1 and flags == []


# The glossary and the objection channel (gu-translation/08 follow-up).
def _item(original, **kw):
    return {"id": 1, "chapter": 1, "n": 1, "mark": 1, "original": original, "translation": "Пер[^1].", "text": "Н", **kw}


def test_glossary_block_holds_the_termbase_entries_of_paragraph_n_only():
    from gu_pipeline import prompt, termbase
    tb = termbase.Termbase([termbase.parse_line("不甘之心 | сердце горечи | гу | | 1"),
                            termbase.parse_line("春秋蝉 | Цикада | гу | | 1")])
    msg = prompt.note_reviewer("STYLE", [_item("他有不甘之心。")], tb)
    assert "<glossary>\n不甘之心 — сердце горечи\n</glossary>" in msg
    assert "春秋蝉" not in msg
    assert msg.index("<glossary>") < msg.index("<original>")


def test_no_glossary_block_without_a_termbase_or_without_a_match():
    from gu_pipeline import prompt, termbase
    assert "<glossary>" not in prompt.note_reviewer("STYLE", [_item("他有不甘之心。")])
    tb = termbase.Termbase([termbase.parse_line("春秋蝉 | Цикада | гу | | 1")])
    assert "<glossary>" not in prompt.note_reviewer("STYLE", [_item("他有不甘之心。")], tb)


def test_parse_accepts_an_objection_line_beside_a_note_without_a_phrase():
    v, _, bad = notes.parse_answer(verdicts("1 | note | Текст", "1 | objection | 春秋蝉 | Цикада | вариант искажает образ"), {1})
    assert v == {1: ("note", "Текст", None, [("春秋蝉", "Цикада", "вариант искажает образ")])} and bad == []


def test_parse_keeps_a_pipe_inside_the_rationale():
    v, _, bad = notes.parse_answer(verdicts("1 | note | Т", "1 | objection | 春秋蝉 | Цикада | образ | неверен"), {1})
    assert v[1][3] == [("春秋蝉", "Цикада", "образ | неверен")] and bad == []


@pytest.mark.parametrize("lines", [
    ["1 | note | Т", "1 | objection | 春秋蝉 | Цикада"],                       # too few fields
    ["1 | note | Т", "1 | objection | 春秋蝉 | | почему"],                      # empty field
    ["1 | note | Т", "1 | objection | 春秋蝉 | Цикада — образ неверен"],       # dash form
    ["1 | keep", "1 | objection | 春秋蝉 | Цикада | почему"],                    # not beside a note
    ["1 | delete", "1 | objection | 春秋蝉 | Цикада | почему"],
    ["1 | objection | 春秋蝉 | Цикада | почему"],                               # alone
    ["1 | note | Т", "1 | phrase | а | б", "1 | objection | 春秋蝉 | Цикада | почему"],  # beside a phrase
])
def test_parse_flags_a_malformed_or_misplaced_objection_and_keeps_the_rest(lines):
    v, _, bad = notes.parse_answer(verdicts(*lines), {1})
    assert [i for i, _ in bad] == [1] and "objection" in bad[0][1]
    assert all(x[3] == [] for x in v.values())
    assert v.get(1, ("keep",))[0] == lines[0].split(" | ")[1] if len(lines) > 1 else 1 not in v


def test_parse_rejects_a_second_objection_to_one_zh_for_an_id():
    with pytest.raises(notes.NotesError):
        notes.parse_answer(verdicts("1 | note | Т", "1 | objection | 春秋蝉 | Цикада | а", "1 | objection | 春秋蝉 | Жук | б"), {1})


def batches_terms():
    from test_arbiter import OLD
    texts = {**TEXTS, (1, 1): f"{OLD}[^1].", (3, 1): f"{OLD}[^1]."}
    return [with_notes(answer(chs()[:2], texts), {1: ["[^1]: Заметка А", "[^2]: Заметка Б"]}),
            with_notes(answer(chs()[2:], texts), {3: ["[^1]: Заметка В"]})]


def cfg_terms(root):
    import dataclasses
    return dataclasses.replace(cfg_for(root), term_check=True)


def test_boundary_queues_a_valid_objection_in_the_translators_format_and_flags_an_invalid_one(repo):
    call, seen = calls(*batches_terms(), verdicts("1 | note | Новая А", "1 | objection | 春秋蝉 | Цикада Весны | образ искажён",
                                            "2 | note | Новая Б", "2 | objection | 无此词 | Что-то | нет такого"))
    runner.run(cfg_terms(repo), chs(), repo, call=call)
    assert read(repo, "arbiter-queue.txt") == "0001 | objection | 春秋蝉 — Цикада Весны — образ искажён\n"
    assert "arbiter-queue.txt" in git(repo, "show", "--name-only", "--format=").split()
    assert git(repo, "status", "--porcelain", "-uno").strip() == ""
    [rec] = [r for r in read_flags(repo) if r["check"] == "bad_objection_line"]
    assert "无此词" in rec["excerpt"]
    rep = read(repo, "notes-review/0003.md")
    assert "春秋蝉 — Цикада Весны — образ искажён" in rep


def test_objection_to_the_same_ru_is_flagged_not_queued(repo):
    from test_arbiter import OLD
    call, _ = calls(*batches_terms(), verdicts("1 | note | Новая А", f"1 | objection | 春秋蝉 | {OLD} | почему",
                                         "2 | keep", "3 | keep"))
    runner.run(cfg_terms(repo), chs(), repo, call=call)
    assert not (repo / "arbiter-queue.txt").exists()
    assert any(r["check"] == "bad_objection_line" for r in read_flags(repo))


def test_the_reviewer_message_carries_the_glossary_when_term_check_is_on(repo):
    call, seen = calls(*batches_terms(), verdicts("1 | keep", "2 | keep", "3 | keep"))
    runner.run(cfg_terms(repo), chs(), repo, call=call)
    [rev] = reviews(seen)
    assert "<glossary>\n春秋蝉 — " in rev.stdin


def test_boundary_appends_to_an_existing_queue_on_its_own_line(repo):
    (repo / "arbiter-queue.txt").write_text("0001 | collision | старая строка", encoding="utf-8")
    git(repo, "add", "arbiter-queue.txt"); git(repo, "commit", "-qm", "queue")
    call, _ = calls(*batches_terms(), verdicts("1 | note | Новая А", "1 | objection | 春秋蝉 | Цикада Весны | образ", "2 | keep", "3 | keep"))
    runner.run(cfg_terms(repo), chs(), repo, call=call)
    lines = read(repo, "arbiter-queue.txt").splitlines()
    assert lines == ["0001 | collision | старая строка", "0001 | objection | 春秋蝉 — Цикада Весны — образ"]


def test_objection_without_a_termbase_is_flagged_and_not_queued(repo):
    call, _ = calls(*batches_terms(), verdicts("1 | note | Новая А", "1 | objection | 春秋蝉 | Цикада Весны | образ", "2 | keep", "3 | keep"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    assert not (repo / "arbiter-queue.txt").exists()
    [rec] = [r for r in read_flags(repo) if r["check"] == "bad_objection_line"]
    assert "no termbase is loaded" in rec["excerpt"]


def test_chapters_changed_counts_translation_files_only(repo, capsys):
    call, _ = calls(*batches_terms(), verdicts("1 | keep", "2 | keep", "3 | note | Заметка В", "3 | objection | 春秋蝉 | Цикада Весны | образ"))
    runner.run(cfg_terms(repo), chs(), repo, call=call)
    assert "arbiter-queue.txt" in git(repo, "show", "--name-only", "--format=").split()
    assert "глав изменено 0" in capsys.readouterr().out


def test_boundary_survives_a_malformed_objection_line(repo):
    call, _ = calls(*batches_terms(), verdicts("1 | note | Новая А", "1 | objection | 春秋蝉 | Цикада — образ", "2 | keep", "3 | keep"))
    runner.run(cfg_terms(repo), chs(), repo, call=call)
    assert not (repo / "arbiter-queue.txt").exists()
    assert any(r["check"] == "bad_objection_line" for r in read_flags(repo))
    assert "[^1]: Новая А" in "".join(p.read_text(encoding="utf-8") for p in (repo / "translation/ru").rglob("*.md"))
