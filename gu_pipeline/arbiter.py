from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from . import checks, common, engine, ledger, mechanics, mirror, prompt, termbase
from .common import QUEUE_FILE, TERMBASE_FILE, HardStop, flag, out_path
from .config import Config
from .corpus import Chapter

ARBITER_DIR = "arbiter"
MAX_EXCERPTS = 3
MAX_TAKEN_EXCERPTS = 2
MAX_EARLY_EXCERPTS = 2
_TAKEN = re.compile(r"\((?:suspected alias of|ru already used for) (.+)\)\s*$")
_FOOTNOTE_DEF = re.compile(r"\[\^\d+\]:")
_MARKS = re.compile(r"\[\^\d+\]")
_ZH = re.compile(r"^\s*([㐀-鿿豈-﫿]{2,})")


class ArbiterError(ValueError):
    pass


@dataclass(frozen=True)
class Decision:
    id: int
    kind: str  # "keep" | "change" | "local" (a keep with a paragraph instruction in `ru`, paragraph in `n`)
    # | "note" (common_word items only: `ru` is the text put in front of the примечание)
    zh: str = ""
    ru: str = ""
    n: int = 0


def report_path(boundary: int) -> str:
    return f"{ARBITER_DIR}/{boundary:04d}.md"


# Work of an unfinished boundary run, outside git: the арбитр answer and each глава's ретроправка result,
# so that an interrupted run resumes instead of paying for every call again. It is tied to the queue and
# термбаза it was made from (any edit to them starts over) and is removed once the boundary commits.
# The ретроправка calls are independent sessions, so resuming mixes nothing.
class Progress:
    def __init__(self, root: Path, boundary: int, inputs: str):
        self.path = root / ARBITER_DIR / f"{boundary:04d}.progress.json"
        self.inputs = hashlib.sha256(inputs.encode()).hexdigest()
        data = {}
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
        if data.get("inputs") != self.inputs:
            data = {"inputs": self.inputs, "answer": None, "retro": {}}
        self.data = data

    @property
    def answer(self) -> tuple[list[Decision], str, str | None] | None:
        a = self.data["answer"]
        return a and ([Decision(*d) for d in a["decisions"]], a["log"], a["sid"])

    def save_answer(self, decisions: list[Decision], log: str, sid: str | None) -> None:
        self.data["answer"] = {"decisions": [[d.id, d.kind, d.zh, d.ru, d.n] for d in decisions], "log": log, "sid": sid}
        self._write()

    def retro(self, zh: str, gid: int) -> dict | None:
        return self.data["retro"].get(f"{zh}|{gid}")

    def save_retro(self, zh: str, gid: int, result: dict) -> None:
        self.data["retro"][f"{zh}|{gid}"] = result
        self._write()

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def drop(self) -> None:
        self.path.unlink(missing_ok=True)


def missing_boundaries(root: Path, period: int, done_upto: int) -> list[int]:
    return common.missing_boundaries(root, period, done_upto, report_path)


_ANSWER = re.compile(r"\A\s*<decisions>\n(.*?)</decisions>\s*<log>\n(.*?)</log>\s*\Z", re.S)


def parse_answer(text: str | None, ids: set[int]) -> tuple[list[Decision], str]:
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
        elif len(f) == 4 and f[1] == "note" and f[2] and f[3]:
            out.append(Decision(int(f[0]), "note", f[2], f[3]))
        elif len(f) == 4 and f[1] == "local" and f[2].isdigit() and f[3]:
            out.append(Decision(int(f[0]), "local", "", f[3], int(f[2])))
        else:
            raise ArbiterError(f"bad decision line {ln[:60]!r}")
    return out, m.group(2).strip()


def split_translation(text: str) -> tuple[str, list[str], list[str]]:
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
    return [k for k in dict.fromkeys([zh, *(a for e in tb.entries if e.zh == zh for a in e.aliases)]) if len(k) > 1]


def _line(e: termbase.Entry) -> str:
    return " — ".join([e.zh, e.ru, e.type, *([e.note] if e.note else [])]) + (
        "" if e.status == termbase.CURRENT else f" ({e.status})")


# A key counts only outside the longer termbase zh/aliases that contain it (an entry of its own),
# unless that longer one is another key of the same entry.
def _masks(keys: list[str], tb: termbase.Termbase | None) -> dict[str, list[str]]:
    longer = {t for e in tb.entries for t in (e.zh, *e.aliases)} if tb else set()
    return {k: sorted((t for t in longer if k in t and t != k and t not in keys), key=len, reverse=True)
            for k in keys}


def _occurs(text: str, masks: dict[str, list[str]]) -> bool:
    for k, longer in masks.items():
        for t in longer:
            text = text.replace(t, "\0" * len(t))
        if k in text:
            return True
    return False


def _excerpts(ch: Chapter, root: Path, keys: list[str], skip: tuple[str, ...] | list[str] = (),
              tb: termbase.Termbase | None = None, masks: dict[str, list[str]] | None = None,
              ) -> list[tuple[int, str, str]]:
    masks = masks or _masks(keys, tb)
    hits = [n for n, p in enumerate(ch.paragraphs, 1) if _occurs(p, masks) and not any(k in p for k in skip)]
    body = _translation_body(root, ch) if hits else []
    return [(n, ch.paragraphs[n - 1], body[n - 1] if body else "") for n in hits]


# X of an alias or collision: its entry and the first translated chapter where X occurs without the item's zh,
# so that the арбитр can compare the two referents.
def _taken(text: str, zh: str, tb: termbase.Termbase, chapters: list[Chapter], root: Path) -> dict | None:
    m = _TAKEN.search(text)
    entry = m and next(iter(sorted((e for e in tb.entries if e.zh == m.group(1)),
                                   key=lambda e: e.status != termbase.CURRENT)), None)
    if not entry:
        return None
    keys, skip = _keys(tb, entry.zh), _keys(tb, zh)
    masks = _masks(keys, tb)
    for ch in chapters:
        found = _excerpts(ch, root, keys, skip, tb, masks)
        if found and found[0][2]:
            return {"line": _line(entry), "zh": entry.zh, "chapter": ch.global_number,
                    "excerpts": found[:MAX_TAKEN_EXCERPTS]}
    return {"line": _line(entry), "zh": entry.zh, "chapter": None, "excerpts": []}


# A common word (kind `common_word`): the earliest translated paragraphs before its first chapter that hold it,
# one chapter after another, so that the арбитр sees how the word is used where it is not a term.
def _early(zh: str, first: int, tb: termbase.Termbase, chapters: list[Chapter], root: Path) -> list[tuple[int, int, str, str]]:
    keys = _keys(tb, zh)
    masks = _masks(keys, tb)
    out: list[tuple[int, int, str, str]] = []
    for ch in chapters:
        if ch.global_number >= first or len(out) >= MAX_EARLY_EXCERPTS:
            break
        found = _excerpts(ch, root, keys, tb=tb, masks=masks)
        if found and found[0][2]:
            out.append((ch.global_number, *found[0]))
    return out


def _item(i: int, q: tuple[int, str, str], tb: termbase.Termbase, chapters: list[Chapter], root: Path) -> dict:
    gid, kind, text = q
    zh, ch = _zh(text, tb), next((c for c in chapters if c.global_number == gid), None)
    excerpts = _excerpts(ch, root, _keys(tb, zh), tb=tb) if zh and ch else []
    return {"id": i, "chapter": gid, "kind": kind, "text": text, "excerpts": excerpts[:MAX_EXCERPTS],
            "current": [_line(e) for e in tb.entries
                        if e.status == termbase.CURRENT and zh and (zh == e.zh or zh in e.aliases)],
            "taken": _taken(text, zh, tb, chapters, root) if zh and kind in ("alias", "collision") else None,
            "early": _early(zh, gid, tb, chapters, root) if zh and kind == "common_word" else []}


def _ask(cfg: Config, root: Path, message: str, ids: set[int], step_call, boundary: int):
    return common.ask_twice("arbiter", cfg, root, message, ids, step_call, boundary, parse_answer, ArbiterError)


def _norm(text: str) -> str:
    return " ".join(text.split()).replace("ё", "е").replace("Ё", "Е")


# The log entry `№id. …` of a decision that cites a rule must quote the style text verbatim in «…».
def _bad_rule(d: Decision, log: str, style: str) -> bool:
    ms = list(re.finditer(r"^№(\d+)\.", log, re.M))
    entry = next((log[m.start():ms[i + 1].start() if i + 1 < len(ms) else len(log)]
                  for i, m in enumerate(ms) if int(m.group(1)) == d.id), "")
    if not re.search("правил", entry, re.I):
        return False
    text = _norm(style)
    return not any(q.strip() and _norm(q) in text for q in re.findall(r"«([^»]*)»", entry))


def _reject_kind(d: Decision, kind: str, tb: termbase.Termbase) -> str | None:
    if d.kind != "keep" and (kind == "common_word") != (d.kind == "note"):
        return f"решение {d.kind} не подходит для {kind}"
    if d.kind == "note":
        if not any(e.zh == d.zh and e.status == termbase.CURRENT for e in tb.entries):
            return f"термин {d.zh} не найден среди действующих записей термбазы"
        if "|" in d.ru or "\n" in d.ru:
            return "примечание не должно содержать | и переводов строки"
    return None


def _reject(d: Decision, tb: termbase.Termbase, done: set[str], log: str = "", style: str = "") -> str | None:
    cur = next((e for e in tb.entries if e.zh == d.zh and e.status == termbase.CURRENT), None)
    if cur is None:
        return f"термин {d.zh} не найден среди действующих записей термбазы"
    if d.zh in done:
        return f"термин {d.zh} уже менялся в этом запуске"
    ru = termbase.fold_yo(d.ru)
    spelling = " ".join(ru.split())
    if "|" in d.ru or spelling == " ".join(termbase.fold_yo(cur.ru).split()):
        return f"неподходящий вариант {d.ru!r}"
    key = termbase.ru_key(ru)
    if key and any(e is not cur and termbase.ru_key(e.ru) == key and e.status == termbase.CURRENT for e in tb.entries):
        return f"вариант {d.ru!r} уже занят другой записью"
    if any(e.zh == d.zh and e.status == termbase.OBSOLETE
           and " ".join(termbase.fold_yo(e.ru).split()) == spelling for e in tb.entries):
        return f"вариант {d.ru!r} уже заменён ранее (возврат к устаревшему варианту)"
    if _bad_rule(d, log, style):
        return "ссылка на правило без дословной цитаты из стиля"
    return None


# Entries that contain the changed zh and still hold the old variant: the арбитр's change may not fit them.
def _compound(tb: termbase.Termbase, old: termbase.Entry, new: termbase.Entry) -> list[str]:
    term = checks._lemma_seq(old.ru)
    return [f"{e.zh} — {e.ru}: contains {new.zh}, still has «{old.ru}»" for e in tb.entries
            if e.status == termbase.CURRENT and e.zh != new.zh and new.zh in e.zh
            and checks._contains(checks._lemma_seq(e.ru), term)]


# Any doubt about the answer ignores it whole.
def _fixed_paragraphs(res: engine.Result, asked: set[int], body: list[str]) -> dict[int, str] | None:
    if res.failure or res.text is None:
        return None
    if not res.text.strip():  # no paragraph to fix had the old variant
        return {}
    try:
        fixed = mirror.parse_paragraphs(res.text)
    except mirror.ParseError:
        return None
    if not set(fixed) <= asked or any(checks.CJK.search(t) for t in fixed.values()):
        return None
    if any(_MARKS.findall(t) != _MARKS.findall(body[n - 1]) for n, t in fixed.items()):
        return None
    return {n: mechanics._yo(t) for n, t in fixed.items()}


# The sentence guard of the ретроправка: it only splits text to find what the model changed, so it needs no quotes or
# dashes (unlike _starts_sentence, which decides whether a capital belongs to the sentence or to the term).
_SENTENCE_END = re.compile(r"(?<=[.!?\u2026])\s+")


def _sentences(paragraph: str) -> list[str]:
    return [x for x in _SENTENCE_END.split(paragraph) if x.strip()]


def _only_term_sentences(before: str, after: str, old_ru: str) -> bool:
    kept = set(_sentences(after))
    term = checks._lemma_seq(old_ru)
    return all(checks._contains(checks._lemma_seq(s), term) for s in _sentences(before) if s not in kept)


_END = ".!?\u2026"
_CLOSING_QUOTES = "\u00bb\u201c\u201d\""  # » “ ” " (the last two also open: only after _END do they count as closing)
_DASHES = "\u2014\u2013"


# True when the text in front of a word ends a sentence: paragraph start, sentence-end punctuation, a closing quote
# that follows it («Стой!» Цикада), or a dialogue dash that itself starts a sentence (`. — `, `» — `).
# An abbreviation ("т. е. цикада") counts as a sentence end: its capital is not told from the sentence's.
def _starts_sentence(before: str) -> bool:
    b = before.rstrip()
    if b[-1:] in _DASHES and b:
        b = b[:-1].rstrip()
        return not b or b[-1] in _END or b[-1] in _CLOSING_QUOTES
    return not b or b[-1] in _END or (b[-1] in _CLOSING_QUOTES and b[-2:-1] in _END)


# A case-only change needs a paragraph only where an occurrence of the term has a word whose first-letter case
# (in each part of a hyphenated word) differs from the new variant. A word at the start of a sentence is exempt:
# its capital is the sentence's, not the term's.
def _wrong_case(paragraph: str, old_ru: str, new_ru: str) -> bool:
    new_words = [t.word for t in checks.tokens(new_ru)]
    for occurrence in checks.term_occurrences(paragraph, old_ru):
        for j, t in enumerate(occurrence):
            if j == 0 and _starts_sentence(t.before):
                continue
            parts, new_parts = t.word.split("-"), new_words[j].split("-")
            if len(parts) != len(new_parts) or any(p[:1].isupper() != q[:1].isupper() for p, q in zip(parts, new_parts)):
                return True
    return False


# Case-only: the variants are equal after casefold, ё -> е and whitespace collapse, punctuation kept
# (unlike termbase.ru_key), and have the same lemmas.
def _case_only(old_ru: str, new_ru: str) -> bool:
    def norm(ru: str) -> str:
        return " ".join(ru.casefold().replace("ё", "е").split())
    return checks._lemma_seq(old_ru) == checks._lemma_seq(new_ru) and norm(old_ru) == norm(new_ru)


def _retro_chapter(cfg: Config, root: Path, tb: termbase.Termbase, ch: Chapter, body: list[str], bad: list[int],
                   old: termbase.Entry, new: termbase.Entry, style: str, step_call, stored: dict, boundary: int,
                   ) -> tuple[dict[int, str] | None, list[dict]]:
    step = cfg.steps["retropravka"]
    inv = engine.build_invocation("retropravka", step.role_file, step.model, step.effort,
                                  prompt.retropravka(style, tb, ch, body, new.zh, old.ru, new.ru, bad,
                                                     termbase.resolve_core(tb, stored.get(ch.volume, []))),
                                  cwd=root, engine=step.engine)
    res = step_call(inv, {"chapter": ch.global_number, "boundary": boundary})
    ledger.step_line("retropravka", res)
    fixed = _fixed_paragraphs(res, set(bad), body)
    flags: list[dict] = []
    if fixed is None:
        flags.append(flag("retropravka", ch.global_number, None, f"answer unusable, {old.ru} not replaced"))
        return None, flags
    for n in sorted(fixed):  # only sentences with the term may change
        if not _only_term_sentences(body[n - 1], fixed[n], old.ru):
            flags.append(flag("retropravka", ch.global_number, n,
                              f"change rejected: touches sentences without {old.ru}: {fixed[n]}"))
            del fixed[n]
    return fixed, flags


def _retro(cfg: Config, chapters: list[Chapter], root: Path, tb: termbase.Termbase, old: termbase.Entry,
           new: termbase.Entry, style: str, step_call, contents: dict[str, str], boundary: int,
           progress: Progress | None = None) -> tuple[list[dict], list[str]]:
    keys, term = _keys(tb, new.zh), checks._lemma_seq(old.ru)
    case_only = _case_only(old.ru, new.ru)
    masks = _masks(keys, tb)
    flags: list[dict] = []
    lines: list[str] = []
    stored = termbase.read_core(root / termbase.CORE_FILE)  # each глава gets the ядро of its volume
    for ch in chapters:
        path = out_path(root, ch)
        hits = [n for n, p in enumerate(ch.paragraphs, 1) if _occurs(p, masks)]
        if not hits or not path.exists():
            continue
        rel = str(path.relative_to(root))
        text = contents.get(rel) or path.read_text(encoding="utf-8")
        heading, body, notes = split_translation(text)
        if len(body) != len(ch.paragraphs):
            flags.append(flag("retropravka", ch.global_number, None, "translation paragraphs do not match the оригинал"))
            continue
        # only paragraphs whose translation still holds the old variant go to the model
        # (any form of it, even one another entry also holds: the model tells them apart by the original)
        bad = [n for n in hits if checks._contains(checks._lemma_seq(body[n - 1]), term)]
        if case_only:  # the paragraphs already in the new casing need no change
            bad = [n for n in bad if _wrong_case(body[n - 1], old.ru, new.ru)]
        if bad:
            asked = {str(n): body[n - 1] for n in bad}
            done = progress and progress.retro(new.zh, ch.global_number)
            if not done or done["asked"] != asked:  # a translation edited since is asked again
                fixed, f = _retro_chapter(cfg, root, tb, ch, body, bad, old, new, style, step_call, stored, boundary)
                done = {"asked": asked, "fixed": fixed and {str(n): t for n, t in fixed.items()}, "flags": f}
                if progress:
                    progress.save_retro(new.zh, ch.global_number, done)
            fixed = done["fixed"] if done["fixed"] is None else {int(n): t for n, t in done["fixed"].items()}
            flags += done["flags"]
            if fixed:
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
            if f.check == "term_obsolete" and m and m.group(2).startswith(f"{old.ru} →"):
                flags.append(flag("term_obsolete", ch.global_number, int(m.group(1)), m.group(2)))
        # footnotes are outside the ретроправка: a leftover there is only flagged
        flags += [flag("term_obsolete", ch.global_number, None, f"{old.ru} → {new.ru} in footnote: {note}")
                  for note in notes if checks.obsolete_in(note, old.ru, tb)]
    return flags, lines


def run_boundary(cfg: Config, chapters: list[Chapter], root: Path, boundary: int, step_call, style: str) -> None:
    try:
        tb = termbase.Termbase.load(root / TERMBASE_FILE)
        queue = termbase.read_queue(root / QUEUE_FILE)
    except termbase.TermbaseError as e:
        raise HardStop(f"termbase: {e}") from e
    contents: dict[str, str] = {}
    tb_text = (root / TERMBASE_FILE).read_text(encoding="utf-8") if (root / TERMBASE_FILE).exists() else ""
    queue_text = (root / QUEUE_FILE).read_text(encoding="utf-8") if (root / QUEUE_FILE).exists() else ""
    progress = Progress(root, boundary, queue_text + "\0" + tb_text)
    report = [f"# Арбитр, граница {boundary:04d}", "", f"Очередь: {len(queue)}", ""]
    decisions: dict[int, Decision] = {}
    log, sid = "очередь пуста, вызова арбитра не было", None
    if queue:
        ordered = sorted(chapters, key=lambda c: c.global_number)
        items = [_item(i, q, tb, ordered, root) for i, q in enumerate(queue, 1)]
        if progress.answer is None:
            progress.save_answer(*_ask(cfg, root, prompt.arbiter(style, items), {it["id"] for it in items},
                                       step_call, boundary))
        found, log, sid = progress.answer
        decisions = {d.id: d for d in found}
        contents[QUEUE_FILE] = ""
    flags: list[dict] = []
    done: set[str] = set()
    try:
        report += ["## Решения", ""]
        for i, (gid, kind, text) in enumerate(queue, 1):
            d, label = decisions.get(i), f"- №{i} (глава {gid:04d}, {kind}): "
            why = d and _reject_kind(d, kind, tb)
            if why:
                report.append(label + f"отклонено: {why}")
                flags.append(flag("arbiter_rejected", gid, None, f"{d.zh}: {d.ru}: {why}"))
                continue
            if d and d.kind == "note":
                before = next(e for e in tb.entries if e.zh == d.zh and e.status == termbase.CURRENT)
                after = termbase.Entry(**vars(before))
                note = termbase.fold_yo(d.ru)
                after.note = f"{note}; {before.note}" if before.note else note
                tb_text = termbase.replace_line(tb_text, before, after)
                before.note = after.note
                contents[TERMBASE_FILE] = tb_text
                report.append(label + f"примечание добавлено: {d.zh}: {d.ru}")
                continue
            if d is None or d.kind in ("keep", "local"):
                report.append(label + ("оставлено" if d else "оставлено (решения нет, по умолчанию)"))
                if d and d.kind == "local":
                    report[-1] += f", правка абзаца {d.n}: {d.ru}"
                    flags.append(flag("arbiter_local", gid, d.n, d.ru))
                continue
            why = _reject(d, tb, done, log, style)
            if why:
                report.append(label + f"отклонено: {why}")
                flags.append(flag("arbiter_rejected", gid, None, f"{d.zh}: {d.ru}: {why}"))
                continue
            before, old, new = termbase.supersede(tb, d.zh, d.ru)
            done.add(d.zh)
            tb_text = termbase.rewrite_text(tb_text, before, old, new)
            contents[TERMBASE_FILE] = tb_text
            report.append(label + f"изменено: {d.zh}: {old.ru} -> {new.ru}")
            f, lines = _retro(cfg, chapters, root, tb, old, new, style, step_call, contents, boundary, progress)
            flags += f
            comp = _compound(tb, old, new)
            flags += [flag("arbiter_compound", gid, None, c) for c in comp]
            report += [f"  Составные записи: {c}" for c in comp]
            report += ["  Ретроправка:", *(lines or ["  - глав с термином нет"])]
    except termbase.TermbaseError as e:
        raise HardStop(f"termbase: {e}", sid) from e
    report += ["", "## Журнал арбитра", "", log, ""]
    report += common.flags_report(flags)
    contents[report_path(boundary)] = "\n".join(report)
    common.commit_files(root, contents, f"arbiter: boundary {boundary:04d}, {len(queue)} items, {len(done)} changes", sid)
    progress.drop()
    print(f"Арбитр {boundary:04d}: очередь {len(queue)}, изменений {len(done)}, флагов {len(flags)}")
    common.emit_flags(root, flags, sid)
