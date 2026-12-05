"""Рецензент примечаний at the period boundary, with a fake Engine and a throwaway git repo."""

import json

import pytest

from gu_pipeline import config, notes, runner
from gu_pipeline.config import Config, Step
from gu_pipeline.corpus import Chapter

from test_arbiter import answer, calls, chs, git, read, repo, tr, no_real_codex  # noqa: F401
from test_chronicler import read_flags

LOG = "Проверил примечания."


def verdicts(*lines):
    return "<verdicts>\n" + "".join(f"{x}\n" for x in lines) + f"</verdicts>\n<log>\n{LOG}\n</log>\n"


def with_notes(text, defs):
    """Insert a `<notes>` block before the `</chapter>` of each glava in `defs` {gid: [lines]}."""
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
    steps = {n: Step("m", "low", root / "role.md") for n in ("translator", "pravka")}
    if notes_on:
        steps["note_reviewer"] = Step("mn", "medium", root / "role.md")
    return Config(250, root / "style.md", steps, arbiter_period=3, term_check=False, **kw)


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
    for s in ("春秋蝉飞。", "Один[^1].", "Заметка А", "Заметка Б", "Заметка В", "STYLE-TEXT"):
        assert s in rev.stdin
    assert "Заметка Б" in tr(repo, 1) and "Заметка В" in tr(repo, 3)
    rep = read(repo, "notes-review/0003.md")
    assert LOG in rep and "Просмотрено до главы: 4" in rep
    assert git(repo, "log", "-1", "--format=%s").startswith("note_reviewer")
    assert git(repo, "show", "--name-only", "--format=").split() == ["notes-review/0003.md"]


def test_verdicts_delete_note_phrase_applied_and_renumbered(repo):
    call, seen = calls(*batches(), verdicts("1 | delete", "2 | phrase | Два | Две", "3 | note | Новый текст"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    t1, t3 = tr(repo, 1), tr(repo, 3)
    assert "Один." in t1 and "Заметка А" not in t1
    assert "Две[^1] тут." in t1 and "[^1]: Заметка Б" in t1 and "[^2]" not in t1  # renumbered
    assert "Три[^1]." in t3 and "[^1]: Новый текст" in t3 and "Заметка В" not in t3
    assert not (repo / "flags.jsonl").exists()
    assert git(repo, "status", "--porcelain", "-uno").strip() == ""
    assert set(git(repo, "show", "--name-only", "--format=").splitlines()) == {
        "notes-review/0003.md", "translation/ru/volume 1/1.md", "translation/ru/volume 1/3.md"}


def test_phrase_without_exact_match_is_a_flag_and_text_unchanged(repo):
    call, _ = calls(*batches(), verdicts("2 | phrase | Нет такого | Что-то"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    [rec] = read_flags(repo)
    assert rec["check"] == "note_review" and rec["chapter"] == 1 and rec["n"] == 2
    assert "Два[^2] тут." in tr(repo, 1)


def test_hard_check_failure_discards_the_chapter_with_a_flag(repo):
    call, _ = calls(*batches(), verdicts("1 | phrase | Один | 一", "3 | delete"))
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
    call, _ = calls(first, answer(chs()[2:]), verdicts("1 | delete", "2 | keep"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    assert "[^" not in tr(repo, 1) and "Общая заметка" not in tr(repo, 1)


def test_phrase_does_not_match_inside_footnote_marks(repo):
    call, _ = calls(*batches(), verdicts("1 | phrase | 1 | 9"))
    runner.run(cfg_for(repo), chs(), repo, call=call)
    assert "Один[^1]." in tr(repo, 1)
    [rec] = read_flags(repo)
    assert rec["check"] == "note_review" and rec["chapter"] == 1
