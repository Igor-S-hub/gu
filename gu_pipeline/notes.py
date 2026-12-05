"""Рецензент примечаний: the periodic step on the same boundary as the арбитр, after it (and its ретроправки).
The call only returns verdicts; the script edits files.

Which footnotes are new (no state file): `notes-review/NNNN.md` (NNNN = the boundary, as `arbiter/NNNN.md`) is the
proof the run happened. It holds the line `Просмотрено до главы: N` and one line `Рассмотрено: [глава, "text"]`
per footnote seen (and per replaced text). A run reviews the footnotes of the translated глав up to the last
committed глава whose (глава, text) is in no earlier report, so footnotes a ретроправка added to an already
reviewed глава are sent too. A passed boundary without a report is a missed run and is caught up first on resume. No footnotes: the
file is still written, without a call.

Answer (strict; anything else is unparseable, retried once, then the run stops):

    <verdicts>
    1 | keep
    2 | delete
    3 | note | new note text
    4 | phrase | old Russian phrase | new Russian phrase
    </verdicts>
    <log>
    free Russian text (goes into notes-review/NNNN.md)
    </log>

Each id is a footnote number from the message, at most once; no verdict means keep. Nothing but whitespace
outside the two blocks; `<log>` must not be empty.

Applying: `delete` removes the mark and the definition; `note` swaps the whole note text; `phrase` replaces
`old` by `new` in the paragraph holding the mark, only when `old` occurs there exactly once, otherwise a флаг
(`note_review`). Then the footnotes are renumbered (mechanics.render_md) and the hard checks run on each touched
глава; a глава that fails them keeps its old text and gets a флаг. Report and глав are one commit.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import arbiter, checks, engine, ledger, mechanics, mirror, prompt
from .common import HardStop, flag, out_path
from .config import Config
from .corpus import Chapter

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
    return [b for b in range(period, done_upto + 1, period) if not (root / report_path(b)).exists()]


_SEEN = re.compile(r"^Рассмотрено: (\[.*\])$", re.M)


def reviewed(root: Path, boundary: int) -> set[tuple[int, str]]:
    """(глава, note text) of every footnote seen by the reports below `boundary`."""
    out: set[tuple[int, str]] = set()
    for f in sorted((root / NOTES_DIR).glob("*.md")) if (root / NOTES_DIR).is_dir() else []:
        if f.stem.isdigit() and int(f.stem) < boundary:
            out |= {(g, t) for g, t in map(json.loads, _SEEN.findall(f.read_text(encoding="utf-8")))}
    return out


_ANSWER = re.compile(r"\A\s*<verdicts>\n(.*?)</verdicts>\s*<log>\n(.*?)</log>\s*\Z", re.S)


def parse_answer(text: str | None, ids: set[int]) -> tuple[dict[int, tuple], str]:
    """id -> ("keep",) | ("delete",) | ("note", text) | ("phrase", old, new). Raises NotesError."""
    m = _ANSWER.match(text or "")
    if not m or not m.group(2).strip():
        raise NotesError("answer is not in <verdicts>/<log> form or the log is empty")
    out: dict[int, tuple] = {}
    for ln in m.group(1).splitlines():
        if not ln.strip():
            continue
        f = [x.strip() for x in ln.split("|")]
        if not f[0].isdigit() or int(f[0]) not in ids or int(f[0]) in out:
            raise NotesError(f"bad id in {ln[:60]!r}")
        if f[1:] in (["keep"], ["delete"]):
            v: tuple = (f[1],)
        elif len(f) == 3 and f[1] == "note" and f[2]:
            v = ("note", f[2])
        elif len(f) == 4 and f[1] == "phrase" and f[2] and f[3] and f[2] != f[3]:
            v = ("phrase", f[2], f[3])
        else:
            raise NotesError(f"bad verdict line {ln[:60]!r}")
        out[int(f[0])] = v
    return out, m.group(2).strip()


def collect(chapters: list[Chapter], root: Path, seen: set[tuple[int, str]], upto: int) -> list[dict]:
    """Footnotes of translated глав up to `upto` not in `seen`, numbered from 1 in the order of the text."""
    items: list[dict] = []
    for ch in chapters:
        path = out_path(root, ch)
        if ch.global_number > upto or not path.exists():
            continue
        _, body, notes = arbiter.split_translation(path.read_text(encoding="utf-8"))
        defs = {int(m.group(1)): m.group(2) for m in map(_DEF.match, notes) if m}
        if len(body) != len(ch.paragraphs):
            continue
        for n, p in enumerate(body, 1):
            for k in map(int, _MARK.findall(p)):
                if k in defs and (ch.global_number, defs[k]) not in seen:
                    items.append({"id": len(items) + 1, "chapter": ch.global_number, "n": n, "mark": k,
                                  "original": ch.paragraphs[n - 1], "translation": p, "text": defs[k]})
    return items


def _ask(cfg: Config, root: Path, message: str, ids: set[int], step_call, boundary: int):
    step = cfg.steps["note_reviewer"]
    inv = engine.build_invocation("note_reviewer", step.role_file, step.model, step.effort, message, cwd=root)
    err = ""
    for _ in range(2):
        res = step_call(inv, {"boundary": boundary})
        ledger.step_line("note_reviewer", res)
        if res.failure:
            raise HardStop(f"note_reviewer engine {res.failure.kind}: {res.failure.message[:300]}", res.session_id)
        try:
            return (*parse_answer(res.text, ids), res.session_id)
        except NotesError as e:
            err = str(e)
    raise HardStop(f"note_reviewer: unparseable answer twice ({err})", res.session_id)


def _replace_outside_marks(p: str, old: str, new: str) -> str:
    """Replace `old` by `new` in the text between footnote marks (the caller checked it occurs exactly once)."""
    parts = re.split(r"(\[\^\d+\])", p)
    return "".join(x if _MARK.fullmatch(x) else x.replace(old, new) for x in parts)


def _apply(ch: Chapter, text: str, todo: list[tuple[dict, tuple]]) -> tuple[str | None, list[str], list[dict]]:
    """The new text of one глава (None: nothing changed or rejected), report lines, флаги."""
    heading, body, notes = arbiter.split_translation(text)
    defs = {int(m.group(1)): m.group(2) for m in map(_DEF.match, notes) if m}
    lines: list[str] = []
    flags: list[dict] = []
    for it, v in todo:
        n, k = it["n"], it["mark"]
        where = f"- №{it['id']} (глава {ch.global_number:04d}, [{n}]): "
        if v[0] == "delete":
            body = [re.sub(rf"\[\^{k}\]", "", p) for p in body]  # every mark, not only in paragraph n
            defs.pop(k, None)
            lines.append(where + "примечание удалено")
        elif v[0] == "note":
            defs[k] = mechanics._yo(v[1])
            lines.append(where + "текст примечания заменён")
        elif v[0] == "phrase":
            old, new = v[1], mechanics._yo(v[2])
            if sum(x.count(old) for x in re.split(r"\[\^\d+\]", body[n - 1])) != 1 or "[^" in old + new:
                flags.append(flag("note_review", ch.global_number, n,
                                  f"phrase replacement not applied (no exact single match): {old} -> {new}"))
                lines.append(where + "фраза не найдена точно, флаг")
            else:
                body[n - 1] = _replace_outside_marks(body[n - 1], old, new)
                lines.append(where + f"фраза заменена: {old} -> {new}")
    title = _TITLE.match(heading)
    parsed = mirror.ParsedChapter(ch.global_number, title.group(1) if title else heading,
                                  list(enumerate(body, 1)), sorted(defs.items()))
    bad = checks.hard([parsed], [ch])
    if bad:
        d = "; ".join(f"{f.check} {f.detail}" for f in bad)
        return (None, [f"- глава {ch.global_number:04d}: правки отменены, жёсткие проверки: {d}"],
                [flag("note_review", ch.global_number, None, f"changes discarded, hard checks failed: {d}")])
    new_text = mechanics.render_md(ch.global_number, parsed)  # renumbers the footnotes
    return (new_text if new_text != text else None), lines, flags


def run_boundary(cfg: Config, chapters: list[Chapter], root: Path, boundary: int, done_upto: int, step_call,
                 style: str) -> None:
    """One рецензент run for `boundary`: ask, apply, write `notes-review/NNNN.md`, commit. Raises HardStop."""
    items = collect(chapters, root, reviewed(root, boundary), done_upto)
    verdicts: dict[int, tuple] = {}
    log, sid = "новых примечаний нет, вызова рецензента не было", None
    if items:
        verdicts, log, sid = _ask(cfg, root, prompt.note_reviewer(style, items), {it["id"] for it in items},
                                  step_call, boundary)
    contents: dict[str, str] = {}
    flags: list[dict] = []
    lines: list[str] = []
    by_id = {c.global_number: c for c in chapters}
    for gid in sorted({it["chapter"] for it in items}):
        todo = [(it, verdicts[it["id"]]) for it in items
                if it["chapter"] == gid and verdicts.get(it["id"], ("keep",))[0] != "keep"]
        if not todo:
            continue
        path = out_path(root, by_id[gid])
        new, ls, fl = _apply(by_id[gid], path.read_text(encoding="utf-8"), todo)
        lines += ls
        flags += fl
        if new is not None:
            contents[str(path.relative_to(root))] = new
    kept = sum(1 for it in items if verdicts.get(it["id"], ("keep",))[0] == "keep")
    seen = [(it["chapter"], it["text"]) for it in items]
    seen += [(it["chapter"], mechanics._yo(verdicts[it["id"]][1])) for it in items if verdicts.get(it["id"], ("",))[0] == "note"]
    report = [f"# Рецензент примечаний, граница {boundary:04d}", "", f"Просмотрено до главы: {done_upto}",
              *(f"Рассмотрено: {json.dumps(list(x), ensure_ascii=False)}" for x in seen),
              f"Примечаний: {len(items)}, оставлено: {kept}", "", "## Решения", "", *(lines or ["- изменений нет"]), "",
              "## Журнал рецензента", "", log, ""]
    if flags:
        report += ["## Флаги", "", *(f"- глава №{f['chapter']} {f['check']}: {f['excerpt'][:120]}" for f in flags), ""]
    contents[report_path(boundary)] = "\n".join(report)
    changed = len(contents) - 1
    arbiter._commit(root, contents, f"note_reviewer: boundary {boundary:04d}, {len(items)} notes, "
                    f"{changed} chapters changed", sid)
    print(f"Рецензент примечаний {boundary:04d}: примечаний {len(items)}, глав изменено {changed}, флагов {len(flags)}")
    if flags:
        ledger.record_flags(root / "flags.jsonl", [], flags, sid)
    for fl in flags:
        ledger.flag_line(fl)
