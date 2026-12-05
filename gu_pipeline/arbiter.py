"""Арбитр and ретроправка: the periodic step. Both calls only return results; the script edits files.

Boundary rule (Progress, no state file): with period P the boundaries are P, 2P, 3P, ... A boundary is
passed when the last committed глава number reaches it. The run happens at the first пачка boundary where
that holds, so a пачка that skips the exact multiple still triggers it. `arbiter/NNNN.md` (NNNN = the multiple,
zero-padded to 4 digits) is the proof the run happened; a passed boundary without that file is a missed run and
is caught up first on resume (see `missing_boundaries`). An empty queue still writes the file, without a call.

The queue (`arbiter-queue.txt`, see termbase.py) is handed to the арбитр whole, item by item numbered from 1,
each with excerpts the script pulls (the paragraphs of the item's глава that contain its zh: оригинал and
translation). The queue is emptied by the run; an item without a decision keeps the fixed variant.

Арбитр answer (strict; anything else is unparseable, retried once, then the run stops with the queue intact):

    <decisions>
    1 | keep
    2 | change | zh | new ru
    </decisions>
    <log>
    free Russian text: what was decided and why (goes into arbiter/NNNN.md)
    </log>

Each id is an item number, at most once; the `<decisions>` block may be empty; `<log>` must not be empty;
nothing but whitespace outside the two blocks. A `change` for a zh that has no current termbase entry, a new
ru that is empty, contains `|`, equals the current one or is taken by another current entry, or a second
change of the same zh in one run, is rejected with a note in the report and nothing changes.

An applied `change`: the old entry becomes `устаревший`, a new current entry is added (termbase.supersede),
every translated глава whose оригинал contains the zh (or an alias) gets one ретроправка call. It sees the
paragraphs with the term (plus neighbours as context) and returns only the corrected `[n]` paragraphs among
those with the term (as for the правка); an answer that fails, touches other paragraphs, brings CJK or
changes the footnote marks is ignored whole and flagged (`retropravka`). A corrected paragraph may only drop
sentences that contain the old variant (any word form); otherwise that paragraph's change is rejected and
flagged (`retropravka`). The term check then always confirms the old variant is gone; leftovers become флаги (`term_obsolete`). Everything applied
(report, termbase, queue, глав) is one commit.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import checks, engine, ledger, mechanics, mirror, prompt, termbase
from .common import QUEUE_FILE, TERMBASE_FILE, HardStop, flag, out_path
from .config import Config
from .corpus import Chapter

ARBITER_DIR = "arbiter"
MAX_EXCERPTS = 3
_FOOTNOTE_DEF = re.compile(r"\[\^\d+\]:")
_MARKS = re.compile(r"\[\^\d+\]")
_ZH = re.compile(r"^\s*([㐀-鿿豈-﫿]{2,})")


class ArbiterError(ValueError):
    pass


@dataclass(frozen=True)
class Decision:
    id: int
    kind: str  # "keep" | "change"
    zh: str = ""
    ru: str = ""


def report_path(boundary: int) -> str:
    return f"{ARBITER_DIR}/{boundary:04d}.md"


def missing_boundaries(root: Path, period: int, done_upto: int) -> list[int]:
    """Passed boundaries (multiples of `period` up to the last committed глава number) without a report file."""
    return [b for b in range(period, done_upto + 1, period) if not (root / report_path(b)).exists()]


_ANSWER = re.compile(r"\A\s*<decisions>\n(.*?)</decisions>\s*<log>\n(.*?)</log>\s*\Z", re.S)


def parse_answer(text: str | None, ids: set[int]) -> tuple[list[Decision], str]:
    """The strict арбитр answer (format in the module docstring). Raises ArbiterError."""
    m = _ANSWER.match(text or "")
    if not m or not m.group(2).strip():
        raise ArbiterError("answer is not in <decisions>/<log> form or the log is empty")
    out: list[Decision] = []
    for ln in m.group(1).splitlines():
        if not ln.strip():
            continue
        f = [x.strip() for x in ln.split("|")]
        if not f[0].isdigit() or int(f[0]) not in ids or any(d.id == int(f[0]) for d in out):
            raise ArbiterError(f"bad decision id in {ln[:60]!r}")
        if f[1:] == ["keep"]:
            out.append(Decision(int(f[0]), "keep"))
        elif len(f) == 4 and f[1] == "change" and f[2] and f[3]:
            out.append(Decision(int(f[0]), "change", f[2], f[3]))
        else:
            raise ArbiterError(f"bad decision line {ln[:60]!r}")
    return out, m.group(2).strip()


def split_translation(text: str) -> tuple[str, list[str], list[str]]:
    """A committed translation md: (heading, body paragraphs, footnote definitions)."""
    blocks = text.strip().split("\n\n")
    return (blocks[0], [b for b in blocks[1:] if not _FOOTNOTE_DEF.match(b)],
            [b for b in blocks[1:] if _FOOTNOTE_DEF.match(b)])


def _translation_body(root: Path, ch: Chapter) -> list[str]:
    path = out_path(root, ch)
    if not path.exists():
        return []
    body = split_translation(path.read_text(encoding="utf-8"))[1]
    return body if len(body) == len(ch.paragraphs) else []


def _zh(text: str, tb: termbase.Termbase) -> str | None:
    m = _ZH.match(text)
    if m:
        return m.group(1)
    return next(iter(sorted((k for k in tb.keys() if k in text), key=len, reverse=True)), None)


def _keys(tb: termbase.Termbase, zh: str) -> list[str]:
    """zh plus the aliases of its entries (no single-character keys): what finds the term in the оригинал."""
    return [k for k in dict.fromkeys([zh, *(a for e in tb.entries if e.zh == zh for a in e.aliases)]) if len(k) > 1]


def _item(i: int, q: tuple[int, str, str], tb: termbase.Termbase, by_id: dict[int, Chapter], root: Path) -> dict:
    gid, kind, text = q
    zh, ch = _zh(text, tb), by_id.get(q[0])
    excerpts = []
    if zh and ch:
        body, keys = _translation_body(root, ch), _keys(tb, zh)
        excerpts = [(n, p, body[n - 1] if body else "") for n, p in enumerate(ch.paragraphs, 1)
                    if any(k in p for k in keys)]
    return {"id": i, "chapter": gid, "kind": kind, "text": text, "excerpts": excerpts[:MAX_EXCERPTS],
            "current": [f"{e.zh} — {e.ru}" for e in tb.entries
                        if e.status == termbase.CURRENT and zh and (zh == e.zh or zh in e.aliases)]}


def _ask(cfg: Config, root: Path, message: str, ids: set[int], step_call, boundary: int):
    step = cfg.steps["arbiter"]
    inv = engine.build_invocation("arbiter", step.role_file, step.model, step.effort, message, cwd=root)
    err = ""
    for _ in range(2):
        res = step_call(inv, {"boundary": boundary})
        ledger.step_line("arbiter", res)
        if res.failure:
            raise HardStop(f"arbiter engine {res.failure.kind}: {res.failure.message[:300]}", res.session_id)
        try:
            return (*parse_answer(res.text, ids), res.session_id)
        except ArbiterError as e:
            err = str(e)
    raise HardStop(f"arbiter: unparseable answer twice ({err})", res.session_id)


def _reject(d: Decision, tb: termbase.Termbase, done: set[str]) -> str | None:
    cur = next((e for e in tb.entries if e.zh == d.zh and e.status == termbase.CURRENT), None)
    if cur is None:
        return f"термин {d.zh} не найден среди действующих записей термбазы"
    if d.zh in done:
        return f"термин {d.zh} уже менялся в этом запуске"
    if "|" in d.ru or d.ru == cur.ru:
        return f"неподходящий вариант {d.ru!r}"
    if any(e.ru == d.ru and e.status == termbase.CURRENT for e in tb.entries):
        return f"вариант {d.ru!r} уже занят другой записью"
    return None


def _fixed_paragraphs(res: engine.Result, asked: set[int], body: list[str]) -> dict[int, str] | None:
    """The corrected paragraphs, or None when the answer is unusable (any doubt ignores the whole answer)."""
    if res.failure or not res.text:
        return None
    try:
        fixed = mirror.parse_paragraphs(res.text)
    except mirror.ParseError:
        return None
    if not set(fixed) <= asked or any(checks.CJK.search(t) for t in fixed.values()):
        return None
    if any(_MARKS.findall(t) != _MARKS.findall(body[n - 1]) for n, t in fixed.items()):
        return None
    return {n: mechanics._yo(t) for n, t in fixed.items()}


_SENTENCE_END = re.compile(r"(?<=[.!?\u2026])\s+")


def _sentences(paragraph: str) -> list[str]:
    return [x for x in _SENTENCE_END.split(paragraph) if x.strip()]


def _only_term_sentences(before: str, after: str, old_ru: str) -> bool:
    """True when every sentence that disappeared from the paragraph contains the old variant (any word form)."""
    kept = set(_sentences(after))
    term = checks._lemma_seq(old_ru)
    return all(checks._contains(checks._lemma_seq(s), term) for s in _sentences(before) if s not in kept)


def _retro(cfg: Config, chapters: list[Chapter], root: Path, tb: termbase.Termbase, old: termbase.Entry,
           new: termbase.Entry, style: str, step_call, contents: dict[str, str], boundary: int,
           ) -> tuple[list[dict], list[str]]:
    """One ретроправка call per translated глава with the term in its оригинал. Updates `contents` (path -> text)."""
    step = cfg.steps["retropravka"]
    keys = _keys(tb, new.zh)
    flags: list[dict] = []
    lines: list[str] = []
    for ch in chapters:
        path = out_path(root, ch)
        bad = [n for n, p in enumerate(ch.paragraphs, 1) if any(k in p for k in keys)]
        if not bad or not path.exists():
            continue
        rel = str(path.relative_to(root))
        text = contents.get(rel) or path.read_text(encoding="utf-8")
        heading, body, notes = split_translation(text)
        if len(body) != len(ch.paragraphs):
            flags.append(flag("retropravka", ch.global_number, None, "translation paragraphs do not match the оригинал"))
            continue
        inv = engine.build_invocation("retropravka", step.role_file, step.model, step.effort,
                                      prompt.retropravka(style, tb, ch, body, new.zh, old.ru, new.ru, bad), cwd=root)
        res = step_call(inv, {"chapter": ch.global_number, "boundary": boundary})
        ledger.step_line("retropravka", res)
        fixed = _fixed_paragraphs(res, set(bad), body)
        if fixed is None:
            flags.append(flag("retropravka", ch.global_number, None, f"answer unusable, {old.ru} not replaced"))
        else:
            for n in sorted(fixed):  # only sentences with the term may change
                if not _only_term_sentences(body[n - 1], fixed[n], old.ru):
                    flags.append(flag("retropravka", ch.global_number, n,
                                      f"change rejected: touches sentences without {old.ru}: {fixed[n]}"))
                    del fixed[n]
            body = [fixed.get(n, t) for n, t in enumerate(body, 1)]
            fixed_text = "\n\n".join([heading, *body, *notes]) + "\n"
            if fixed_text != text:
                contents[rel] = fixed_text
        lines.append(f"  - глава №{ch.global_number}: абзацы {', '.join(map(str, bad))}"
                     + ("" if fixed is not None else " (ответ не принят)"))
        # the term check confirms the old variant is gone (always, whatever `term_check` says)
        parsed = mirror.ParsedChapter(ch.global_number, "", list(enumerate(body, 1)))
        for f in checks.soft(parsed, ch, tb, terms=True):
            m = re.match(r"\[(\d+)\]\s*(.*)", f.detail, re.S)
            if f.check == "term_obsolete" and m and f"{old.ru} ->" in m.group(2):
                flags.append(flag("term_obsolete", ch.global_number, int(m.group(1)), m.group(2)))
    return flags, lines


def run_boundary(cfg: Config, chapters: list[Chapter], root: Path, boundary: int, step_call, style: str) -> None:
    """One арбитр run for `boundary`: ask, apply the results, write `arbiter/NNNN.md`, commit. Raises HardStop."""
    try:
        tb = termbase.Termbase.load(root / TERMBASE_FILE)
        queue = termbase.read_queue(root / QUEUE_FILE)
    except termbase.TermbaseError as e:
        raise HardStop(f"termbase: {e}") from e
    by_id = {c.global_number: c for c in chapters}
    contents: dict[str, str] = {}
    report = [f"# Арбитр, граница {boundary:04d}", "", f"Очередь: {len(queue)}", ""]
    decisions: dict[int, Decision] = {}
    log, sid = "очередь пуста, вызова арбитра не было", None
    if queue:
        items = [_item(i, q, tb, by_id, root) for i, q in enumerate(queue, 1)]
        found, log, sid = _ask(cfg, root, prompt.arbiter(style, items), {it["id"] for it in items}, step_call, boundary)
        decisions = {d.id: d for d in found}
        contents[QUEUE_FILE] = ""
    flags: list[dict] = []
    done: set[str] = set()
    try:
        tb_text = (root / TERMBASE_FILE).read_text(encoding="utf-8") if (root / TERMBASE_FILE).exists() else ""
        report += ["## Решения", ""]
        for i, (gid, kind, text) in enumerate(queue, 1):
            d, label = decisions.get(i), f"- №{i} (глава {gid:04d}, {kind}): "
            if d is None or d.kind == "keep":
                report.append(label + ("оставлено" if d else "оставлено (решения нет, по умолчанию)"))
                continue
            why = _reject(d, tb, done)
            if why:
                report.append(label + f"отклонено: {why}")
                continue
            before, old, new = termbase.supersede(tb, d.zh, d.ru)
            done.add(d.zh)
            tb_text = termbase.rewrite_text(tb_text, before, old, new)
            contents[TERMBASE_FILE] = tb_text
            report.append(label + f"изменено: {d.zh}: {old.ru} -> {new.ru}")
            f, lines = _retro(cfg, chapters, root, tb, old, new, style, step_call, contents, boundary)
            flags += f
            report += ["  Ретроправка:", *(lines or ["  - глав с термином нет"])]
    except termbase.TermbaseError as e:
        raise HardStop(f"termbase: {e}", sid) from e
    report += ["", "## Журнал арбитра", "", log, ""]
    if flags:
        report += ["## Флаги", "", *(f"- глава №{f['chapter']} {f['check']}: {f['excerpt'][:120]}" for f in flags), ""]
    contents[report_path(boundary)] = "\n".join(report)
    _commit(root, contents, f"arbiter: boundary {boundary:04d}, {len(queue)} items, {len(done)} changes", sid)
    print(f"Арбитр {boundary:04d}: очередь {len(queue)}, изменений {len(done)}, флагов {len(flags)}")
    if flags:
        ledger.record_flags(root / "flags.jsonl", [], flags, sid)
    for fl in flags:
        ledger.flag_line(fl)


def _commit(root: Path, contents: dict[str, str], msg: str, sid: str | None) -> None:
    """Write all files and commit them together; on any failure restore every file and stage nothing."""
    saved = {f: (root / f).read_bytes() if (root / f).exists() else None for f in contents}
    try:
        for f, text in contents.items():
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            (root / f).write_text(text, encoding="utf-8")
        subprocess.run(["git", "add", "--", *contents], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", msg, "--", *contents], cwd=root, check=True, capture_output=True)
    except (subprocess.CalledProcessError, OSError) as e:
        for f, old in saved.items():
            if old is None:
                (root / f).unlink(missing_ok=True)
            else:
                (root / f).write_bytes(old)
        subprocess.run(["git", "reset", "-q", "--", *contents], cwd=root, capture_output=True)
        detail = e.stderr.decode(errors="replace") if isinstance(e, subprocess.CalledProcessError) else str(e)
        raise HardStop(f"commit: {detail[:300]}", sid) from e
