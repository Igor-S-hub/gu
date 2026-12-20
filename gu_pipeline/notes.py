from __future__ import annotations

import json
import re
from pathlib import Path

from . import arbiter, checks, common, engine, ledger, mechanics, mirror, prompt
from .common import OUT_DIR, QUEUE_FILE, TERMBASE_FILE, HardStop, flag, out_path
from .config import Config
from .corpus import Chapter
from . import termbase
from .termbase import CURRENT, Termbase, TermbaseError

NOTES_DIR = "notes-review"
_UPTO = re.compile(r"^Просмотрено до главы: (\d+)$", re.M)
_MARK = re.compile(r"\[\^(\d+)\]")
_DEF = re.compile(r"\[\^(\d+)\]: (.*)", re.S)
_TITLE = re.compile(r"## Глава \d+\. (.*)")


class NotesError(ValueError):
    pass


def report_path(boundary: int) -> str:
    return f"{NOTES_DIR}/{boundary:04d}.md"


def missing_boundaries(root: Path, period: int, done_upto: int) -> list[int]:
    return common.missing_boundaries(root, period, done_upto, report_path)


_SEEN = re.compile(r"^Рассмотрено: (\[.*\])$", re.M)


# Seen footnotes are (глава, text) pairs, not a глава watermark, so footnotes a ретроправка added to an already
# reviewed глава are sent too.
def reviewed(root: Path, boundary: int) -> set[tuple[int, str]]:
    out: set[tuple[int, str]] = set()
    for f in sorted((root / NOTES_DIR).glob("*.md")) if (root / NOTES_DIR).is_dir() else []:
        if f.stem.isdigit() and int(f.stem) < boundary:
            out |= {(g, t) for g, t in map(json.loads, _SEEN.findall(f.read_text(encoding="utf-8")))}
    return out


_ANSWER = re.compile(r"\A\s*<verdicts>\n(.*?)</verdicts>\s*<log>\n(.*?)</log>\s*\Z", re.S)


# A verdict is (action, note text or None, (old, new) or None, [(zh, ru, why), ...]). The phrase pair comes only with
# a delete or a note, when the change touches the phrase itself (gu-translation/08). An objection to the termbase
# comes only with a note that has no phrase, at most one per zh. A malformed or misplaced objection line does not
# spoil the answer: it comes back in the third item as (id, message), for a bad_objection_line flag.
def parse_answer(text: str | None, ids: set[int]) -> tuple[dict[int, tuple], str, list[tuple[int, str]]]:
    m = _ANSWER.match(text or "")
    if not m or not m.group(2).strip():
        raise NotesError("answer is not in <verdicts>/<log> form or the log is empty")
    actions: dict[int, tuple] = {}
    phrases: dict[int, tuple[str, str]] = {}
    objections: list[tuple[int, str, tuple[str, str, str] | None]] = []
    bad: list[tuple[int, str]] = []
    for ln in m.group(1).splitlines():
        if not ln.strip():
            continue
        f = [x.strip() for x in ln.split("|")]
        if not f[0].isdigit() or int(f[0]) not in ids:
            raise NotesError(f"bad id in {ln[:60]!r}")
        i = int(f[0])
        if f[1:2] == ["objection"]:
            g = [x.strip() for x in ln.split("|", 4)]
            objections.append((i, ln.strip(), (g[2], g[3], g[4]) if len(g) == 5 and all(g[2:]) else None))
            continue
        if len(f) == 4 and f[1] == "phrase" and f[2] and f[3] and f[2] != f[3]:
            if i in phrases:
                raise NotesError(f"second phrase for id {i}")
            phrases[i] = (f[2], f[3])
            continue
        if i in actions:
            raise NotesError(f"second verdict for id {i}")
        if f[1:] in (["keep"], ["delete"]):
            actions[i] = (f[1], None)
        elif len(f) == 3 and f[1] == "note" and f[2] and not f[2].startswith("[^"):
            actions[i] = ("note", f[2])
        else:
            raise NotesError(f"bad verdict line {ln[:60]!r}")
    for i in phrases:
        if actions.get(i, ("keep",))[0] == "keep":
            raise NotesError(f"phrase for id {i} without delete or note")
    queued: dict[int, list[tuple[str, str, str]]] = {}
    for i, ln, o in objections:
        if o is None:
            bad.append((i, f"malformed objection line, expected id | objection | zh | ru | rationale: {ln[:120]}"))
        elif actions.get(i, ("keep",))[0] != "note" or i in phrases:
            bad.append((i, f"objection only beside a note without a phrase: {ln[:120]}"))
        elif any(q[0] == o[0] for q in queued.get(i, [])):
            raise NotesError(f"second objection to {o[0]} for id {i}")
        else:
            queued.setdefault(i, []).append(o)
    return ({i: (*a, phrases.get(i), queued.get(i, [])) for i, a in actions.items()},
            m.group(2).strip(), bad)


def collect(chapters: list[Chapter], root: Path, seen: set[tuple[int, str]], upto: int) -> list[dict]:
    items: list[dict] = []
    for ch in chapters:
        path = out_path(root, ch)
        if ch.global_number > upto or not path.exists():
            continue
        _, body, notes = arbiter.split_translation(path.read_text(encoding="utf-8"))
        defs = {int(m.group(1)): m.group(2) for m in map(_DEF.match, notes) if m}
        if len(body) != len(ch.paragraphs):
            continue
        taken: set[int] = set()
        for n, p in enumerate(body, 1):  # one item per footnote, at its first mark
            for k in map(int, _MARK.findall(p)):
                if k in defs and k not in taken and (ch.global_number, defs[k]) not in seen:
                    taken.add(k)
                    items.append({"id": len(items) + 1, "chapter": ch.global_number, "n": n, "mark": k,
                                  "original": ch.paragraphs[n - 1], "translation": p, "text": defs[k]})
    return items


def _ask(cfg: Config, root: Path, message: str, ids: set[int], step_call, boundary: int):
    return common.ask_twice("note_reviewer", cfg, root, message, ids, step_call, boundary, parse_answer, NotesError)


def _replace_outside_marks(p: str, old: str, new: str) -> str:
    parts = re.split(r"(\[\^\d+\])", p)
    return "".join(x if _MARK.fullmatch(x) else x.replace(old, new) for x in parts)


# The sentences of a paragraph as (start, end) offsets; marks that follow a terminator stay with their sentence,
# quotes are not boundaries, so direct speech stays whole. Not arbiter._sentences: that returns strings only and
# needs whitespace after a terminator; here offsets are needed and every terminator splits.
_SENTENCE = re.compile(rf"[^{arbiter._END}]+(?:[{arbiter._END}]+(?:\[\^\d+\])*)?|[{arbiter._END}]+(?:\[\^\d+\])*")


def _marked_sentences(p: str, k: int, drop_mark: bool) -> list[tuple[int, int]]:
    """Offsets of the sentences carrying mark [^k]; in the paragraph with that mark removed when drop_mark."""
    mark = f"[^{k}]"
    out = []
    for m in _SENTENCE.finditer(p):
        if mark in m.group():
            a, b = m.span()
            if drop_mark:
                a, b = (len(p[:x].replace(mark, "")) for x in (a, b))
            out.append((a, b))
    return out


def _match_span(p: str, old: str) -> tuple[int, int]:
    """Offsets of the single match of old outside the marks (the caller checked there is exactly one)."""
    pos = 0
    for part in re.split(r"(\[\^\d+\])", p):
        if not _MARK.fullmatch(part) and old in part:
            return pos + part.index(old), pos + part.index(old) + len(old)
        pos += len(part)
    raise ValueError(old)


def _kept_variants(before: str, after: str, tb: Termbase) -> list[str]:
    """The current termbase ru variants that occur fewer times in after than in before."""
    b, a = (checks._lemma_seq(_MARK.sub(" ", x)) for x in (before, after))
    seqs = [(e.ru, checks._lemma_seq(e.ru)) for e in tb.entries if e.status == CURRENT]
    return [ru for ru, seq in seqs if len(checks._spans(a, seq)) < len(checks._spans(b, seq))]


def _term_findings(ch: Chapter, body: list[str], tb: Termbase) -> set[tuple[str, str]]:
    parsed = mirror.ParsedChapter(ch.global_number, "", list(enumerate(body, 1)))
    return {(f.check, f.detail) for f in checks.soft(parsed, ch, tb, terms=True)
            if f.check in ("term_missing", "term_obsolete")}


def _apply(ch: Chapter, text: str, todo: list[tuple[dict, tuple]], tb: Termbase | None
           ) -> tuple[str | None, list[str], list[dict], int]:
    heading, body, notes = arbiter.split_translation(text)
    before = list(body)
    defs = {int(m.group(1)): m.group(2) for m in map(_DEF.match, notes) if m}
    lines: list[str] = []
    flags: list[dict] = []
    applied = 0
    for it, (action, note, phrase, *_) in todo:
        n, k = it["n"], it["mark"]
        where = f"- №{it['id']} (глава {ch.global_number:04d}, [{n}]): "
        new_body = [re.sub(rf"\[\^{k}\]", "", p) for p in body] if action == "delete" else list(body)
        if phrase:
            # The whole verdict waits on the phrase: a deleted note beside an unchanged calque reads worse than both.
            # A delete drops its mark first, so a phrase may span the place where the mark stood.
            old, new = mechanics._yo(phrase[0]), mechanics._yo(phrase[1])
            if sum(x.count(old) for x in re.split(r"\[\^\d+\]", new_body[n - 1])) != 1 or "[^" in old + new:
                flags.append(flag("note_review", ch.global_number, n,
                                  f"verdict not applied, phrase without an exact single match: {old} -> {new}"))
                lines.append(where + "фраза не найдена точно, вердикт не применён, флаг")
                continue
            a, b = _match_span(new_body[n - 1], old)
            if not any(x <= a and b <= y for x, y in _marked_sentences(body[n - 1], k, action == "delete")):
                flags.append(flag("note_review", ch.global_number, n,
                                  f"verdict not applied, phrase outside the sentence with the mark: {old} -> {new}"))
                lines.append(where + "фраза вне предложения с меткой, вердикт не применён, флаг")
                continue
            replaced = _replace_outside_marks(new_body[n - 1], old, new)
            lost = _kept_variants(new_body[n - 1], replaced, tb) if tb is not None else []
            if lost:
                flags.append(flag("note_review", ch.global_number, n,
                                  f"verdict not applied, phrase drops a termbase variant {lost}: {old} -> {new}"))
                lines.append(where + f"фраза убирает вариант из термбазы {lost}, вердикт не применён, флаг")
                continue
            new_body[n - 1] = replaced
            lines.append(where + f"фраза заменена: {old} -> {new}")
        body = new_body
        applied += 1
        if action == "delete":
            defs.pop(k, None)
            lines.append(where + "примечание удалено")
        else:
            defs[k] = mechanics._yo(note)
            lines.append(where + "текст примечания заменён")
    title = _TITLE.match(heading)
    parsed = mirror.ParsedChapter(ch.global_number, title.group(1) if title else heading,
                                  list(enumerate(body, 1)), sorted(defs.items()))
    bad = checks.hard([parsed], [ch])
    if bad:
        d = "; ".join(f"{f.check} {f.detail}" for f in bad)
        return (None, [f"- глава {ch.global_number:04d}: правки отменены, жёсткие проверки: {d}"],
                [flag("note_review", ch.global_number, None, f"changes discarded, hard checks failed: {d}")], 0)
    if tb is not None and body != before:  # a new phrase may drop a закреплённый вариант or bring back an old one
        for check, detail in sorted(_term_findings(ch, body, tb) - _term_findings(ch, before, tb)):
            m = re.match(r"\[(\d+)\]\s*(.*)", detail, re.S)
            flags.append(flag(check, ch.global_number, int(m.group(1)) if m else None, m.group(2) if m else detail))
    new_text = mechanics.render_md(ch.number, parsed)  # renumbers the footnotes
    return (new_text if new_text != text else None), lines, flags, applied


def _load_termbase(root: Path) -> Termbase:
    try:
        return Termbase.load(root / TERMBASE_FILE)
    except TermbaseError as e:
        raise HardStop(f"termbase: {e}") from e


def run_boundary(cfg: Config, chapters: list[Chapter], root: Path, boundary: int, done_upto: int, step_call,
                 style: str) -> None:
    items = collect(chapters, root, reviewed(root, boundary), done_upto)
    verdicts: dict[int, tuple] = {}
    bad_lines: list[tuple[int, str]] = []
    log, sid = "новых примечаний нет, вызова рецензента не было", None
    tb = _load_termbase(root) if cfg.term_check else None
    if items:
        verdicts, log, bad_lines, sid = _ask(cfg, root, prompt.note_reviewer(style, items, tb), {it["id"] for it in items},
                                  step_call, boundary)
    contents: dict[str, str] = {}
    flags: list[dict] = []
    lines: list[str] = []
    by_id = {c.global_number: c for c in chapters}
    applied = 0
    for gid in sorted({it["chapter"] for it in items}):
        todo = [(it, verdicts[it["id"]]) for it in items
                if it["chapter"] == gid and verdicts.get(it["id"], ("keep",))[0] != "keep"]
        if not todo:
            continue
        path = out_path(root, by_id[gid])
        new, ls, fl, ap = _apply(by_id[gid], path.read_text(encoding="utf-8"), todo, tb)
        applied += ap
        lines += ls
        flags += fl
        if new is not None:
            contents[str(path.relative_to(root))] = new
    queue: list[str] = []
    by_item = {it["id"]: it for it in items}
    for i, why in bad_lines:
        it = by_item[i]
        flags.append(flag("bad_objection_line", it["chapter"], it["n"], why))
        lines.append(f"- №{i}: возражение к термбазе отклонено ({why})")
    for it in items:
        for zh, ru, why in verdicts.get(it["id"], ("keep", None, None, []))[3]:
            problem = termbase.objection_problem(tb, zh, ru) if tb is not None else "no termbase is loaded"
            if problem:
                flags.append(flag("bad_objection_line", it["chapter"], it["n"], f"{problem}: {zh} — {ru} — {why}"))
                lines.append(f"- №{it['id']}: возражение к термбазе отклонено ({problem}): {zh} — {ru}")
            else:
                queue.append(termbase.queue_line(it["chapter"], "objection", f"{zh} — {ru} — {why}"))
                lines.append(f"- №{it['id']}: возражение к термбазе отправлено арбитру: {zh} — {ru} — {why}")
    if queue:
        qpath = root / QUEUE_FILE
        contents[QUEUE_FILE] = termbase.append_queue(qpath.read_text(encoding="utf-8") if qpath.exists() else "", queue)
    seen = [(it["chapter"], it["text"]) for it in items]
    seen += [(it["chapter"], mechanics._yo(verdicts[it["id"]][1])) for it in items
             if verdicts.get(it["id"], ("",))[0] == "note"]
    report = [f"# Рецензент примечаний, граница {boundary:04d}", "", f"Просмотрено до главы: {done_upto}",
              *(f"Рассмотрено: {json.dumps(list(x), ensure_ascii=False)}" for x in seen),
              f"Примечаний: {len(items)}, применено вердиктов: {applied}", "", "## Решения", "", *(lines or ["- изменений нет"]), "",
              "## Журнал рецензента", "", log, ""]
    report += common.flags_report(flags)
    contents[report_path(boundary)] = "\n".join(report)
    changed = len([f for f in contents if f.startswith(OUT_DIR + "/")])
    common.commit_files(root, contents, f"note_reviewer: boundary {boundary:04d}, {len(items)} notes, "
                        f"{changed} chapters changed", sid)
    print(f"Рецензент примечаний {boundary:04d}: примечаний {len(items)}, глав изменено {changed}, флагов {len(flags)}")
    common.emit_flags(root, flags, sid)
