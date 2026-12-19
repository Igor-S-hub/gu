import json
import subprocess

import pytest

from gu_pipeline import arbiter, config, engine, prompt, runner, termbase
from gu_pipeline.config import Config, Step
from gu_pipeline.corpus import Chapter

from test_run_loop import commits, win
from test_chronicler import read_flags

OLD, NEW = "Весенняя Осенняя Цикада", "Цикада Весны и Осени"
TERM = f"春秋蝉 | {OLD} | гу | | 1\n"
QUEUE = "0001 | objection | 春秋蝉 — Цикада Весны и Осени — так естественнее\n"
LOG = "Решено заменить вариант: новый точнее."
CHANGE = f"<decisions>\n1 | change | 春秋蝉 | {NEW}\n</decisions>\n<log>\n{LOG}\n</log>\n"
KEEP = "<decisions>\n1 | keep\n</decisions>\n<log>\nОставляем как есть.\n</log>\n"


def chs():
    return [Chapter(1, 1, 1, "t1", ["春秋蝉飞。", "乙。"], 100), Chapter(1, 2, 2, "t2", ["丙。"], 100),
            Chapter(1, 3, 3, "t3", ["春秋蝉。", "丁。", "戊。"], 100), Chapter(1, 4, 4, "t4", ["己。"], 100)]


def answer(chapters, texts=None):
    texts = texts or {}
    return "".join(
        f'<chapter id="{c.global_number:04d}">\n<title>Заголовок {c.number}</title>\n'
        + "".join(f"[{i}] {texts.get((c.global_number, i), f'Абзац {i}.')}\n"
                  for i in range(1, len(c.paragraphs) + 1)) + "</chapter>\n" for c in chapters)


T1 = {(1, 1): f"{OLD} летит.", (3, 1): f"{OLD} здесь."}


def two_batches():
    return [answer(chs()[:2], T1), answer(chs()[2:], T1)]


@pytest.fixture(autouse=True)
def no_real_agent(monkeypatch):
    monkeypatch.setattr(engine, "read_limits", lambda eng, mode: engine.Limits(win(1), win(1)))


def git(root, *a):
    return subprocess.run(["git", *a], cwd=root, check=True, capture_output=True, text=True).stdout


def make_cfg(root, period=3, arbiter=True, term_check=True):
    steps = {n: Step("codex", "m", "low", root / "role.md") for n in ("translator", "pravka")}
    if arbiter:
        steps |= {"arbiter": Step("codex", "ma", "medium", root / "role.md"), "retropravka": Step("codex", "mr", "low", root / "role.md")}
    return Config(250, root / "style.md", steps, term_check=term_check, arbiter_period=period, limit=80, limit_week=80)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "role.md").write_text("role")
    (tmp_path / "style.md").write_text("STYLE-TEXT")
    (tmp_path / "termbase.txt").write_text(TERM)
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def queued(root, text=QUEUE):
    (root / "arbiter-queue.txt").write_text(text)
    git(root, "add", ".")
    git(root, "commit", "-qm", "queue")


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


def tr(root, n):
    return read(root, f"translation/ru/volume 1/{n}.md")


# --- boundary rule and the report file ---

def test_period_defaults_to_50_and_arbiter_needs_retropravka(tmp_path):
    from test_mechanics_config import card_cfg
    assert config.load(card_cfg(tmp_path, steps=())).arbiter_period == 50
    other = tmp_path / "o"
    other.mkdir()
    assert config.load(card_cfg(other, extra="arbiter_period = 20\n", steps=())).arbiter_period == 20
    third = tmp_path / "p"
    third.mkdir()
    with pytest.raises(config.ConfigError, match="retropravka"):
        config.load(card_cfg(third, steps=("arbiter",)))
    fourth = tmp_path / "q"
    fourth.mkdir()
    assert config.load(card_cfg(fourth, steps=("arbiter", "retropravka"))).arbiter_enabled


def test_boundary_fires_at_first_pachka_reaching_the_multiple_even_when_it_skips_it(repo):
    call, seen = calls(*two_batches())
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call, limit_chapters=2)
    assert not (repo / "arbiter").exists()  # #2 < 3
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert (repo / "arbiter/0003.md").exists()  # the пачка 3-4 reached 3
    assert not (repo / "arbiter/0006.md").exists()


def test_empty_queue_writes_the_report_without_a_call_and_commits_it_alone(repo):
    call, seen = calls(*two_batches())
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert [i.step for i in seen] == ["translator", "translator"]
    assert "0003" in read(repo, "arbiter/0003.md")
    assert commits(repo)[0].startswith("arbiter") and commits(repo)[1].startswith("translate")
    assert git(repo, "show", "--name-only", "--format=").split() == ["arbiter/0003.md"]


def test_missed_run_is_caught_up_first_on_resume(repo):
    call, _ = calls(*two_batches())
    runner.run(make_cfg(repo, period=3, arbiter=False), chs(), repo, call=call)
    assert not (repo / "arbiter").exists()
    queued(repo)
    more = chs() + [Chapter(1, 5, 5, "t5", ["庚。"], 100)]
    call, seen = calls(KEEP, answer(more[4:]))
    runner.run(make_cfg(repo, period=3), more, repo, call=call)
    assert [i.step for i in seen] == ["arbiter", "translator"]
    assert (repo / "arbiter/0003.md").exists()


def test_catch_up_with_nothing_left_to_translate(repo):
    call, _ = calls(*two_batches())
    runner.run(make_cfg(repo, period=3, arbiter=False), chs(), repo, call=call)
    call, seen = calls()
    assert runner.run(make_cfg(repo, period=3), chs(), repo, call=call) == 0
    assert (repo / "arbiter/0003.md").exists() and seen == []


# --- the арбитр call ---

def test_arbiter_gets_excerpts_of_original_and_translation_and_keep_changes_nothing(repo):
    queued(repo)
    call, seen = calls(*two_batches(), KEEP)
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    arb = [i for i in seen if i.step == "arbiter"]
    assert len(arb) == 1 and len(seen) == 3
    msg = arb[0].stdin
    assert "春秋蝉飞。" in msg and f"{OLD} летит." in msg and "так естественнее" in msg
    assert "丙。" not in msg
    assert msg.index("STYLE-TEXT") < msg.index("春秋蝉飞。")
    assert read(repo, "termbase.txt") == TERM
    assert read(repo, "arbiter-queue.txt") == ""
    assert "Оставляем как есть." in read(repo, "arbiter/0003.md")
    assert tr(repo, 1).count(OLD) == 1


def test_variant_change_obsoletes_old_and_fixes_only_sentences_with_the_term(repo):
    queued(repo)
    call, seen = calls(*two_batches(), CHANGE, f"[1] {NEW} летит.", f"[1] {NEW} здесь.")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert [i.step for i in seen] == ["translator", "translator", "arbiter", "retropravka", "retropravka"]
    tb = termbase.Termbase.load(repo / "termbase.txt")
    assert [(e.ru, e.status) for e in tb.entries] == [(OLD, "устаревший"), (NEW, "действующий")]
    assert f"{NEW} летит." in tr(repo, 1) and OLD not in tr(repo, 1) + tr(repo, 3)
    assert "Абзац 2." in tr(repo, 1)  # untouched
    assert "丙。" not in seen[3].stdin + seen[4].stdin  # глава 2 has no term: no call
    retro = seen[3].stdin
    assert "春秋蝉飞。" in retro and OLD in retro and NEW in retro and "STYLE-TEXT" in retro
    assert LOG in read(repo, "arbiter/0003.md")
    assert not (repo / "flags.jsonl").exists()
    assert commits(repo)[0].startswith("arbiter")
    files = git(repo, "show", "--name-only", "--format=").splitlines()
    assert {"arbiter/0003.md", "termbase.txt", "arbiter-queue.txt", "translation/ru/volume 1/1.md",
            "translation/ru/volume 1/3.md"} == set(files)
    assert git(repo, "status", "--porcelain", "-uno").strip() == ""


def test_new_variant_from_the_arbiter_is_stored_without_yo(repo):
    queued(repo)
    change = CHANGE.replace(NEW, "Цикада Ёлки")
    call, _ = calls(*two_batches(), change, "[1] Цикада Елки летит.", "[1] Цикада Елки здесь.")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    tb = termbase.Termbase.load(repo / "termbase.txt")
    assert [(e.ru, e.status) for e in tb.entries] == [(OLD, "устаревший"), ("Цикада Елки", "действующий")]
    assert "ё" not in (repo / "termbase.txt").read_text().lower()


def test_leftover_old_variant_after_retropravka_becomes_a_flag(repo):
    queued(repo)
    call, _ = calls(*two_batches(), CHANGE, f"[1] {NEW} летит.", f"[1] {OLD} опять.")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    [rec] = read_flags(repo)
    assert rec["check"] == "term_obsolete" and rec["chapter"] == 3 and rec["n"] == 1


def test_retropravka_answer_touching_other_paragraphs_is_ignored_and_flagged(repo):
    queued(repo)
    bad = f"[1] {NEW} здесь.\n[3] Чужое."
    call, _ = calls(*two_batches(), CHANGE, f"[1] {NEW} летит.", bad)
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert OLD in tr(repo, 3) and "Чужое" not in tr(repo, 3)
    assert {r["check"] for r in read_flags(repo)} == {"retropravka", "term_obsolete"}


def test_leftover_is_flagged_even_with_term_check_off(repo):
    queued(repo)
    call, _ = calls(*two_batches(), CHANGE, f"[1] {NEW} летит.", f"[1] {OLD} опять.")
    runner.run(make_cfg(repo, period=3, term_check=False), chs(), repo, call=call)
    assert [r["check"] for r in read_flags(repo)] == ["term_obsolete"]


def test_glava_without_the_old_variant_in_its_translation_is_not_sent(repo):
    queued(repo)
    texts = {(1, 1): f"{OLD} летит.", (3, 1): "Она здесь."}
    call, seen = calls(answer(chs()[:2], texts), answer(chs()[2:], texts), CHANGE, f"[1] {NEW} летит.")
    runner.run(make_cfg(repo, period=3, term_check=False), chs(), repo, call=call)
    assert [i.step for i in seen][-2:] == ["arbiter", "retropravka"]  # глава 3 lacks the old variant: no call
    assert "春秋蝉。" not in seen[-1].stdin and "Она здесь." in tr(repo, 3)
    assert not (repo / "flags.jsonl").exists()
    assert "ответ не принят" not in read(repo, "arbiter/0003.md")


def test_empty_retropravka_answer_is_accepted(repo):
    queued(repo)
    call, _ = calls(*two_batches(), CHANGE, f"[1] {NEW} летит.", "")
    runner.run(make_cfg(repo, period=3, term_check=False), chs(), repo, call=call)
    assert f"{OLD} здесь." in tr(repo, 3) and "ответ не принят" not in read(repo, "arbiter/0003.md")


def interrupted(*answers):
    call, seen = calls(*answers)

    def wrapped(inv, usage_path, extra=None):
        if len(seen) == len(answers):
            raise KeyboardInterrupt
        return call(inv, usage_path, extra)
    return wrapped, seen


def test_interrupted_boundary_resumes_without_repeating_calls(repo):
    call, _ = calls(*two_batches())
    runner.run(make_cfg(repo, period=3, arbiter=False), chs(), repo, call=call)
    queued(repo)
    call, _ = interrupted(CHANGE, f"[1] {NEW} летит.")
    with pytest.raises(KeyboardInterrupt):
        runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert (repo / "arbiter/0003.progress.json").exists() and not (repo / "arbiter/0003.md").exists()
    call, seen = calls(f"[1] {NEW} здесь.")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert [i.step for i in seen] == ["retropravka"] and "春秋蝉。" in seen[0].stdin
    assert f"{NEW} летит." in tr(repo, 1) and f"{NEW} здесь." in tr(repo, 3)
    assert LOG in read(repo, "arbiter/0003.md") and not (repo / "arbiter/0003.progress.json").exists()


def test_progress_of_an_edited_queue_is_discarded(repo):
    call, _ = calls(*two_batches())
    runner.run(make_cfg(repo, period=3, arbiter=False), chs(), repo, call=call)
    queued(repo)
    call, _ = interrupted(CHANGE, f"[1] {NEW} летит.")
    with pytest.raises(KeyboardInterrupt):
        runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    queued(repo, QUEUE.replace("так естественнее", "так точнее"))
    call, seen = calls(KEEP)
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert [i.step for i in seen] == ["arbiter"] and OLD in tr(repo, 1)


def test_old_variant_left_in_a_footnote_becomes_a_flag(repo):
    queued(repo)
    second = answer(chs()[2:], {(3, 1): f"{OLD} здесь.[^1]"}).replace(
        "</chapter>", f"<notes>\n[^1]: {OLD} — бессмертный гу.\n</notes>\n</chapter>")
    call, _ = calls(answer(chs()[:2], T1), second, CHANGE, f"[1] {NEW} летит.", f"[1] {NEW} здесь.[^1]")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert f"[^1]: {OLD}" in tr(repo, 3) and f"{NEW} здесь.[^1]" in tr(repo, 3)
    [rec] = read_flags(repo)
    assert rec["check"] == "term_obsolete" and rec["chapter"] == 3 and rec["n"] is None
    assert "footnote" in rec["excerpt"]


def test_collision_item_shows_the_taken_entry_and_its_first_translated_excerpt(repo):
    call, _ = calls(*two_batches())
    runner.run(make_cfg(repo, period=100), chs(), repo, call=call)
    tb = termbase.Termbase([termbase.Entry("春秋蝉", OLD, "гу", "бессмертный гу"),
                            termbase.Entry("甲乙", OLD, "место", first=3)])
    originals = chs()
    originals[2] = Chapter(1, 3, 3, "t3", ["甲乙来。", "丁。", "戊。"], 100)
    item = arbiter._item(1, (3, "collision", f"甲乙 — {OLD} (ru already used for 春秋蝉)"), tb, originals, repo)
    assert item["current"] == [f"甲乙 — {OLD} — место"]
    assert item["taken"] == {"line": f"春秋蝉 — {OLD} — гу — бессмертный гу", "zh": "春秋蝉", "chapter": 1,
                             "excerpts": [(1, "春秋蝉飞。", f"{OLD} летит.")]}
    msg = prompt.arbiter("S", [item])
    assert f"taken: 春秋蝉 — {OLD}" in msg and '<excerpt of="春秋蝉" chapter="0001" n="1">' in msg
    assert arbiter._item(1, (3, "objection", f"甲乙 — X — y"), tb, originals, repo)["taken"] is None


def test_change_to_a_sentence_without_the_term_is_rejected_and_flagged(repo):
    queued(repo)
    first = {**T1, (1, 1): f"{OLD} летит. Он идёт домой."}
    call, _ = calls(answer(chs()[:2], first), answer(chs()[2:], first), CHANGE,
                    f"[1] {NEW} летит. Он бежит домой.", f"[1] {NEW} здесь.")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert "Он идет домой." in tr(repo, 1) and "бежит" not in tr(repo, 1) and NEW not in tr(repo, 1)
    assert [(r["check"], r["chapter"]) for r in read_flags(repo)] == [("retropravka", 1), ("term_obsolete", 1)]


def test_sentence_with_the_term_changes_and_the_others_stay(repo):
    queued(repo)
    first = {**T1, (1, 1): f"{OLD} летит. Он идёт домой."}
    call, _ = calls(answer(chs()[:2], first), answer(chs()[2:], first), CHANGE,
                    f"[1] {NEW} летит. Он идёт домой.", f"[1] {NEW} здесь.")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert f"{NEW} летит. Он идет домой." in tr(repo, 1) and not (repo / "flags.jsonl").exists()


def test_excerpts_and_retropravka_use_zh_plus_aliases(repo):
    (repo / "termbase.txt").write_text(f"春秋蝉 | {OLD} | гу | | 1 | 蝉王\n")
    queued(repo)
    cs = chs()
    cs[1] = Chapter(1, 2, 2, "t2", ["蝉王来。"], 100)
    queued(repo, "0002 | objection | 春秋蝉 — x — y\n")
    call, seen = calls(answer(cs[:2], {(1, 1): f"{OLD} летит.", (2, 1): f"{OLD} пришёл."}), answer(cs[2:], T1),
                       KEEP, )
    runner.run(make_cfg(repo, period=3), cs, repo, call=call)
    assert "蝉王来。" in seen[2].stdin
    assert "春秋蝉" in seen[2].stdin


def test_unknown_term_is_rejected_with_a_note_and_changes_nothing(repo):
    queued(repo)
    ans = ("<decisions>\n1 | change | 不存在 | Нечто\n</decisions>\n<log>\nПопытка.\n</log>\n")
    call, seen = calls(*two_batches(), ans)
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert read(repo, "termbase.txt") == TERM and len(seen) == 3
    assert "отклонено" in read(repo, "arbiter/0003.md")


@pytest.mark.parametrize("bad", ["", "мусор", "<decisions>\n</decisions>", "<decisions>\n9 | keep\n</decisions>\n<log>\nx\n</log>",
                                 "<decisions>\n1 | maybe\n</decisions>\n<log>\nx\n</log>",
                                 "<decisions>\n1 | keep\n</decisions>\n<log>\n\n</log>"])
def test_unparseable_arbiter_answer_twice_stops_and_keeps_the_queue(repo, bad):
    queued(repo)
    call, seen = calls(*two_batches(), bad, bad)
    with pytest.raises(runner.HardStop, match="arbiter"):
        runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert [i.step for i in seen].count("arbiter") == 2
    assert read(repo, "arbiter-queue.txt") == QUEUE and not (repo / "arbiter").exists()
    assert git(repo, "status", "--porcelain", "-uno").strip() == ""


def test_arbiter_and_retropravka_are_their_own_steps_in_usage_jsonl(repo):
    queued(repo)
    call, _ = calls(*two_batches(), CHANGE, f"[1] {NEW} летит.", f"[1] {NEW} здесь.")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    rows = [json.loads(ln) for ln in read(repo, "usage.jsonl").splitlines()]
    assert [r["step"] for r in rows] == ["translator", "translator", "arbiter", "retropravka", "retropravka"]


def test_parse_format():
    d, log = arbiter.parse_answer("<decisions>\n1 | keep\n2 | change | 甲乙 | Ру\n</decisions>\n<log>\nЖурнал\n</log>\n", {1, 2})
    assert [(x.id, x.kind, x.zh, x.ru) for x in d] == [(1, "keep", "", ""), (2, "change", "甲乙", "Ру")] and log == "Журнал"


# --- style-rule quote check ---

def rule_log(entry):
    return f"<decisions>\n1 | change | 春秋蝉 | {NEW}\n</decisions>\n<log>\n{entry}\n</log>\n"


def run_rule(repo, entry, style="STYLE-TEXT\nПравило: «Не  переводить\nимена».  Ёлка."):
    (repo / "style.md").write_text(style)
    queued(repo)
    call, seen = calls(*two_batches(), rule_log(entry), f"[1] {NEW} летит.", f"[1] {NEW} здесь.")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    return read(repo, "termbase.txt"), read(repo, "arbiter/0003.md")


def test_change_citing_a_rule_without_a_real_quote_is_rejected(repo):
    tb, rep = run_rule(repo, "№1. По правилу «Всегда менять» надо менять.")
    assert tb == TERM and "отклонено" in rep


def test_change_citing_a_rule_without_any_quote_is_rejected(repo):
    tb, rep = run_rule(repo, "№1. Это против правил стиля.")
    assert tb == TERM and "отклонено" in rep


def test_change_citing_a_rule_with_a_verbatim_quote_is_applied(repo):
    tb, rep = run_rule(repo, "№1. Правило «Не переводить имена» и «ёлка»: заменить.")
    assert NEW in tb and "изменено" in rep


def test_quote_is_checked_in_its_own_entry_only(repo):
    queued(repo, QUEUE + "0001 | objection | 乙乙 — x — y\n")
    (repo / "style.md").write_text("S «Не переводить имена»")
    ans = ("<decisions>\n1 | change | 春秋蝉 | " + NEW + "\n2 | keep\n</decisions>\n<log>\n"
           "№1. Правило «Не переводить имена».\n№2. Правило «Выдумка».\n</log>\n")
    call, _ = calls(*two_batches(), ans, f"[1] {NEW} летит.", f"[1] {NEW} здесь.")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert NEW in read(repo, "termbase.txt")


# --- local decision ---

def test_parse_local():
    d, _ = arbiter.parse_answer("<decisions>\n1 | local | 139 | Поправить абзац\n</decisions>\n<log>\nЖ\n</log>\n", {1})
    assert (d[0].kind, d[0].n, d[0].ru) == ("local", 139, "Поправить абзац")
    for bad in ("1 | local | x | текст", "1 | local | 3 | ", "1 | local | 3", "1 | local | 3 | a | b"):
        with pytest.raises(arbiter.ArbiterError):
            arbiter.parse_answer(f"<decisions>\n{bad}\n</decisions>\n<log>\nЖ\n</log>\n", {1})


def test_local_is_kept_flagged_and_reported_and_survives_progress(repo):
    queued(repo)
    ans = "<decisions>\n1 | local | 2 | Исправить оборот\n</decisions>\n<log>\n№1. Локально.\n</log>\n"
    prog = arbiter.Progress(repo, 3, "x")
    prog.save_answer(*arbiter.parse_answer(ans, {1}), "sid")
    assert arbiter.Progress(repo, 3, "x").answer[0][0] == arbiter.Decision(1, "local", "", "Исправить оборот", 2)
    call, seen = calls(*two_batches(), ans)
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert len(seen) == 3 and read(repo, "termbase.txt") == TERM
    assert "оставлено, правка абзаца 2: Исправить оборот" in read(repo, "arbiter/0003.md")
    [rec] = read_flags(repo)
    assert (rec["check"], rec["chapter"], rec["n"], rec["excerpt"]) == ("arbiter_local", 1, 2, "Исправить оборот")


# --- ретроправка does not touch a longer term ---

def test_retro_and_excerpts_skip_paragraphs_with_only_a_longer_term(repo):
    (repo / "termbase.txt").write_text(TERM + f"春秋蝉蛊 | {OLD} гу | гу | | 1\n")
    queued(repo, f"0003 | objection | 春秋蝉 — {NEW} — x\n")
    cs = chs()
    cs[0] = Chapter(1, 1, 1, "t1", ["春秋蝉蛊飞。", "乙。"], 100)
    cs[2] = Chapter(1, 3, 3, "t3", ["春秋蝉。", "春秋蝉蛊。", "戊。"], 100)
    t = {(1, 1): f"{OLD} гу летит.", (3, 1): f"{OLD} здесь.", (3, 2): f"{OLD} гу там."}
    call, seen = calls(answer(cs[:2], t), answer(cs[2:], t), CHANGE, f"[1] {NEW} здесь.")
    runner.run(make_cfg(repo, period=3), cs, repo, call=call)
    assert [i.step for i in seen] == ["translator", "translator", "arbiter", "retropravka"]
    assert "春秋蝉蛊。" not in seen[2].stdin and "春秋蝉。" in seen[2].stdin
    assert "春秋蝉蛊飞。" not in seen[3].stdin.split("<change>")[1]
    assert f"{OLD} гу летит." in tr(repo, 1)


# --- compound entries ---

def test_compound_entry_still_holding_the_old_variant_is_flagged(repo):
    (repo / "termbase.txt").write_text(
        "长生 | вечная жизнь | гу | | 1\n长生大道 | великий путь к вечной жизни | гу | | 1\n"
        "长生术 | искусство бессмертия | гу | | 1\n")
    queued(repo, "0001 | objection | 长生 — долголетие — x\n")
    ans = "<decisions>\n1 | change | 长生 | долголетие\n</decisions>\n<log>\n№1. Меняем.\n</log>\n"
    call, seen = calls(*two_batches(), ans)
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    [rec] = read_flags(repo)
    assert (rec["check"], rec["chapter"]) == ("arbiter_compound", 1)
    assert rec["excerpt"] == "长生大道 — великий путь к вечной жизни: contains 长生, still has «вечная жизнь»"
    assert "长生大道" in read(repo, "arbiter/0003.md")


def test_rejected_decision_is_flagged(repo):
    queued(repo)
    ans = "<decisions>\n1 | change | 不存在 | Нечто\n</decisions>\n<log>\nПопытка.\n</log>\n"
    call, _ = calls(*two_batches(), ans)
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    [rec] = read_flags(repo)
    assert (rec["check"], rec["chapter"]) == ("arbiter_rejected", 1)
    assert rec["excerpt"].startswith("不存在: Нечто: термин 不存在")


def test_cross_reference_does_not_cut_a_log_entry(repo):
    tb, rep = run_rule(repo, "№1. Как в №2. Правило «Не переводить имена».")
    assert NEW in tb


# --- common_word items ---

CW = "0003 | common_word | 春秋蝉 — " + OLD + " (common word: in 5 chapters before its first)\n"


def cw_decision(line):
    return f"<decisions>\n{line}\n</decisions>\n<log>\nПримечание.\n</log>\n"


def run_cw(repo, line, termbase_text=TERM):
    (repo / "termbase.txt").write_text(termbase_text)
    queued(repo, CW)
    call, seen = calls(*two_batches(), cw_decision(line))
    runner.run(make_cfg(repo), chs(), repo, call=call)
    return seen


def test_common_word_item_carries_early_excerpts_from_translated_chapters_before_first(repo):
    call, _ = calls(*two_batches())
    runner.run(make_cfg(repo, period=100), chs(), repo, call=call)
    tb = termbase.Termbase.load(repo / "termbase.txt")
    item = arbiter._item(1, (3, "common_word", "春秋蝉 — X (common word: in 1 chapters before its first)"), tb, chs(), repo)
    assert item["early"] == [(1, 1, "春秋蝉飞。", f"{OLD} летит.")]
    msg = prompt.arbiter("S", [item])
    assert '<excerpt of="early" chapter="0001" n="1">' in msg
    assert arbiter._item(1, (3, "objection", "春秋蝉 — X — y"), tb, chs(), repo)["early"] == []


@pytest.mark.parametrize("note,expected", [("", "термин только когда: гу"), ("бессмертный гу", "термин только когда: гу; бессмертный гу")])
def test_note_prepends_to_the_примечание_and_rewrites_nothing_else(repo, note, expected):
    run_cw(repo, "1 | note | 春秋蝉 | термин только когда: гу", f"春秋蝉 | {OLD} | гу | {note} | 1\n")
    assert termbase.Termbase.load(repo / "termbase.txt").entries[0].note == expected
    assert "примечание добавлено" in read(repo, "arbiter/0003.md")


def test_change_on_a_common_word_item_is_rejected_and_flagged(repo):
    run_cw(repo, f"1 | change | 春秋蝉 | {NEW}")
    assert termbase.Termbase.load(repo / "termbase.txt").entries[0].ru == OLD
    assert "отклонено" in read(repo, "arbiter/0003.md")
    assert any(f["check"] == "arbiter_rejected" for f in read_flags(repo))


def test_note_on_another_kind_of_item_is_rejected(repo):
    queued(repo)
    call, _ = calls(*two_batches(), cw_decision("1 | note | 春秋蝉 | x"))
    runner.run(make_cfg(repo), chs(), repo, call=call)
    assert termbase.Termbase.load(repo / "termbase.txt").entries[0].note == ""
    assert "отклонено" in read(repo, "arbiter/0003.md")


def test_parse_note():
    d, _ = arbiter.parse_answer(cw_decision("1 | note | 甲乙 | Текст"), {1})
    assert [(x.kind, x.zh, x.ru) for x in d] == [("note", "甲乙", "Текст")]


@pytest.mark.parametrize("variant", ["елка времени", "Ёлка, Времени!", "ёлка  «времени»"])
def test_change_to_a_ru_held_by_another_entry_is_rejected_ignoring_case_yo_whitespace_and_punctuation(repo, variant):
    (repo / "termbase.txt").write_text(TERM + "甲乙 | Ёлка Времени | гу | | 1\n")
    queued(repo)
    ans = f"<decisions>\n1 | change | 春秋蝉 | {variant}\n</decisions>\n<log>\nПопытка.\n</log>\n"
    call, seen = calls(*two_batches(), ans)
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    assert read(repo, "termbase.txt") == TERM + "甲乙 | Ёлка Времени | гу | | 1\n"
    assert len(seen) == 3 and "уже занят" in read(repo, "arbiter/0003.md")
    [rec] = read_flags(repo)
    assert (rec["check"], rec["chapter"]) == ("arbiter_rejected", 1) and "уже занят" in rec["excerpt"]


def test_change_to_a_punctuation_only_ru_is_not_rejected_as_taken(repo):
    text = TERM + "甲乙 | «» | гу | | 1\n"
    tb, seen = run_change(repo, "...", text)
    assert [(e.zh, e.ru, e.status) for e in tb.entries] == [
        ("春秋蝉", OLD, "устаревший"), ("甲乙", "«»", "действующий"), ("春秋蝉", "...", "действующий")]
    assert "уже занят" not in read(repo, "arbiter/0003.md") and not (repo / "flags.jsonl").exists()
    assert [i.step for i in seen].count("retropravka") == 2


def run_change(repo, ru, termbase_text=TERM):
    """Run one арбитр change of 春秋蝉 to `ru`; the current variant is read from the termbase text."""
    (repo / "termbase.txt").write_text(termbase_text)
    cur = next(e.ru for e in termbase.Termbase.load(repo / "termbase.txt").entries
               if e.zh == "春秋蝉" and e.status == termbase.CURRENT)
    queued(repo)
    ans = f"<decisions>\n1 | change | 春秋蝉 | {ru}\n</decisions>\n<log>\nПопытка.\n</log>\n"
    t = {(1, 1): f"Видна {cur} летит.", (3, 1): f"Видна {cur} здесь."}
    call, seen = calls(answer(chs()[:2], t), answer(chs()[2:], t), ans, f"[1] Видна {ru} летит.", f"[1] Видна {ru} здесь.")
    runner.run(make_cfg(repo, period=3), chs(), repo, call=call)
    return termbase.Termbase.load(repo / "termbase.txt"), seen


def rejected(repo, seen, text, reason):
    assert read(repo, "termbase.txt") == text
    assert [i.step for i in seen] == ["translator", "translator", "arbiter"]
    assert reason in read(repo, "arbiter/0003.md")
    [rec] = read_flags(repo)
    assert rec["check"] == "arbiter_rejected" and reason in rec["excerpt"]


def test_case_only_change_is_accepted_and_goes_through_supersede(repo):
    low = OLD.lower()
    tb, seen = run_change(repo, OLD, f"春秋蝉 | {low} | гу | | 1\n")
    assert [(e.ru, e.status) for e in tb.entries] == [(low, "устаревший"), (OLD, "действующий")]
    assert [i.step for i in seen].count("retropravka") == 2
    assert f"Видна {OLD} летит." in tr(repo, 1) and low not in tr(repo, 1) + tr(repo, 3)
    assert f"изменено: 春秋蝉: {low} -> {OLD}" in read(repo, "arbiter/0003.md")
    assert not (repo / "flags.jsonl").exists()


@pytest.mark.parametrize("variant", ["Весенняя  Осенняя Цикада", " Весенняя Осенняя   Цикада "])
def test_whitespace_only_change_is_rejected_as_the_same_variant(repo, variant):
    tb, seen = run_change(repo, variant)
    rejected(repo, seen, TERM, "неподходящий вариант")


def test_change_back_to_an_obsolete_variant_of_the_same_zh_is_rejected(repo):
    text = f"春秋蝉 | Первая версия | гу | | 1 | | устаревший\n春秋蝉 | Вторая версия | гу | | 1 | | устаревший\n春秋蝉 | {OLD} | гу | | 1\n"
    tb, seen = run_change(repo, "Первая   версия ", text)
    rejected(repo, seen, text, "уже заменён")


def test_obsolete_line_with_extra_whitespace_still_blocks_the_return(repo):
    text = f"春秋蝉 | Первая  версия | гу | | 1 | | устаревший\n春秋蝉 | {OLD} | гу | | 1\n"
    tb, seen = run_change(repo, "Первая версия", text)
    rejected(repo, seen, text, "уже заменён")


def test_longer_revert_cycle_is_rejected(repo):
    text = "春秋蝉 | A a | гу | | 1 | | устаревший\n春秋蝉 | B b | гу | | 1 | | устаревший\n春秋蝉 | C c | гу | | 1\n"
    tb, seen = run_change(repo, "A a", text)
    rejected(repo, seen, text, "уже заменён")


def test_new_spelling_equal_to_an_obsolete_variant_only_under_ru_key_is_accepted(repo):
    text = f"春秋蝉 | первая версия | гу | | 1 | | устаревший\n春秋蝉 | {OLD} | гу | | 1\n"
    tb, _ = run_change(repo, "Первая Версия", text)
    assert [(e.zh, e.ru, e.status) for e in tb.entries] == [
        ("春秋蝉", "первая версия", "устаревший"), ("春秋蝉", OLD, "устаревший"), ("春秋蝉", "Первая Версия", "действующий")]


def test_obsolete_variant_of_a_different_zh_does_not_block(repo):
    text = f"甲乙 | Чужой | гу | | 1 | | устаревший\n春秋蝉 | {OLD} | гу | | 1\n"
    tb, _ = run_change(repo, "Чужой", text)
    assert [(e.zh, e.ru, e.status) for e in tb.entries] == [
        ("甲乙", "Чужой", "устаревший"), ("春秋蝉", OLD, "устаревший"), ("春秋蝉", "Чужой", "действующий")]


# --- ретроправка of a case-only change skips paragraphs whose casing is already right ---

def run_retro(repo, old, new, texts, fixes=("", "")):
    """Change 春秋蝉 from `old` to `new`; `texts` are the translated paragraphs of глава 1 (all hold the term),
    глава 3 holds the term already in the new variant. `fixes` are the ретроправка answers.
    Returns the ретроправка prompts."""
    (repo / "termbase.txt").write_text(f"春秋蝉 | {old} | гу | | 1\n")
    queued(repo)
    ch = [Chapter(1, 1, 1, "t1", ["春秋蝉。"] * len(texts), 100), Chapter(1, 2, 2, "t2", ["丙。"], 100),
          Chapter(1, 3, 3, "t3", ["春秋蝉。"], 100), Chapter(1, 4, 4, "t4", ["己。"], 100)]
    t = {(1, i): s for i, s in enumerate(texts, 1)} | {(3, 1): f"Видна {new}."}
    ans = f"<decisions>\n1 | change | 春秋蝉 | {new}\n</decisions>\n<log>\nПопытка.\n</log>\n"
    call, seen = calls(answer(ch[:2], t), answer(ch[2:], t), ans, *fixes)
    runner.run(make_cfg(repo, period=3), ch, repo, call=call)
    assert [i.step for i in seen][:3] == ["translator", "translator", "arbiter"]
    return [i.stdin for i in seen if i.step == "retropravka"]


def test_case_only_change_sends_only_paragraphs_with_the_wrong_casing(repo):
    [retro] = run_retro(repo, "цикада", "Цикада", ["Видна цикада.", "Видна Цикада.", "Тут цикада и там Цикада."])
    assert "fix: [1], [3]\n</change>" in retro


def test_case_only_change_calls_no_retropravka_when_no_paragraph_needs_it(repo):
    assert run_retro(repo, "цикада", "Цикада", ["Видна Цикада.", "Тут Цикада."]) == []


@pytest.mark.parametrize("text", [
    "Цикада летит.", "Он ушёл. Цикада тут.", "Что? Цикада тут.", "Ну… Цикада тут.", "— Цикада здесь.",
    "– Цикада здесь.", "«Привет». Цикада тут.", "Стой! Цикада тут.", "«Стой!» Цикада тут.",
    "Он сказал: “Стой!” Цикада тут.", "\"Стой!\" Цикада тут.", "— Ну, — сказал он. — Цикада тут.",
    "«Да». — Цикада тут.", "т. е. Цикада тут."])
def test_term_at_the_start_of_a_sentence_does_not_get_a_paragraph_sent(repo, text):
    assert run_retro(repo, "Цикада", "цикада", [text]) == []


@pytest.mark.parametrize("text", [
    "Пришла она — Цикада.", "Он прочёл «Книгу» Цикада.", "Ну, — сказал он — Цикада тут.", "Он ушёл, Цикада тут."])
def test_term_after_a_mid_sentence_dash_or_quote_still_gets_the_paragraph_sent(repo, text):
    [retro] = run_retro(repo, "Цикада", "цикада", [text])
    assert "fix: [1]\n</change>" in retro


def test_sentence_initial_occurrence_is_exempt_but_another_wrong_one_is_sent(repo):
    [retro] = run_retro(repo, "Цикада", "цикада", ["Цикада летит.", "Видна Цикада.", "Цикада и Цикада."])
    assert "fix: [2], [3]\n</change>" in retro


def test_hyphenated_term_is_compared_part_by_part(repo):
    [retro] = run_retro(repo, "Мотылек-нищий", "Мотылек-Нищий", ["Видна Мотылек-нищий.", "Видна Мотылек-Нищий."])
    assert "fix: [1]\n</change>" in retro


def test_multi_word_case_only_change_sends_only_the_paragraphs_with_wrong_casing(repo):
    [retro] = run_retro(repo, "гу силы", "гу Силы", ["Видна гу силы.", "Видна гу Силы.", "Тут Гу силы."])
    assert "fix: [1], [3]\n</change>" in retro


def test_punctuation_only_change_sends_every_paragraph_with_the_term(repo):
    retro = run_retro(repo, "гу «Сила»", "гу Сила", ["Видна гу «Сила».", "Видна гу Сила."])
    assert "fix: [1], [2]\n</change>" in retro[0]


def test_case_only_retropravka_fixes_the_wrong_paragraph_and_leaves_the_right_one_untouched(repo):
    run_retro(repo, "цикада", "Цикада", ["Видна цикада.", "Видна Цикада."], fixes=("[1] Видна Цикада.", ""))
    assert tr(repo, 1).strip().split("\n\n")[1:3] == ["Видна Цикада.", "Видна Цикада."]
    assert "Видна цикада." not in tr(repo, 1)


def test_word_form_only_change_sends_every_paragraph_with_the_term(repo):
    retro = run_retro(repo, "гу Силы", "гу Сила", ["Видна гу Силы.", "Видна гу Сила."])
    assert len(retro) == 2 and "fix: [1], [2]\n</change>" in retro[0]
    assert '<chapter id="0003">' in retro[1]


def test_change_differing_only_by_yo_is_rejected_as_the_same_variant(repo):
    text = "春秋蝉 | Елка Времени | гу | | 1\n"
    tb, seen = run_change(repo, "Ёлка Времени", text)
    rejected(repo, seen, text, "неподходящий вариант")


def test_return_to_an_obsolete_variant_is_rejected_ignoring_yo(repo):
    text = f"春秋蝉 | Еж | гу | | 1 | | устаревший\n春秋蝉 | {OLD} | гу | | 1\n"
    tb, seen = run_change(repo, "Ёж", text)
    rejected(repo, seen, text, "уже заменён")


def test_note_from_the_arbiter_is_stored_without_yo(repo):
    run_cw(repo, "1 | note | 春秋蝉 | Лёгкий термин")
    assert termbase.Termbase.load(repo / "termbase.txt").entries[0].note == "Легкий термин"
