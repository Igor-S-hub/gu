"""Термбаза: a plain line-oriented file kept in git, plus the арбитр queue.

File `termbase.txt` (repo root; a missing file is an empty термбаза).
One entry per line, fields separated by ` | `; blank lines and lines starting with `#` are ignored:

    zh | ru | type | note | first chapter | aliases | status | core

- type: one of TYPES; note: free text (may be empty); first chapter: global глава number (may be empty);
- aliases: zh strings separated by `,` (may be empty); status: `действующий` (default) or `устаревший`;
- core: `core` marks an entry that goes into every prompt (empty otherwise).
Trailing fields may be omitted (at least zh, ru, type). Hand edits are picked up on the next пачка
because the file is read before every пачка. Merging only appends lines, so hand edits and comments survive.

Queue `arbiter-queue.txt`: one item per line, `chapter | kind | text`, kind is `collision`, `alias` (a suspected alias: same ru, overlapping zh) or `objection`.
It is appended on acceptance and committed with the пачка, so it survives a restart.

Only `zh — ru` (plus the note when present) reaches the prompt; type, first chapter, aliases and
status never do. Entries with status `устаревший` are not offered to the переводчик.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

TYPES = ("персонаж", "организация", "место", "гу", "приём", "ступень/понятие", "существо",
         "титул/прозвище", "прочее")
CURRENT, OBSOLETE = "действующий", "устаревший"
SEP = " | "


class TermbaseError(ValueError):
    pass


@dataclass
class Entry:
    zh: str
    ru: str
    type: str
    note: str = ""
    first: int | None = None
    aliases: tuple[str, ...] = ()
    status: str = CURRENT
    core: bool = False

    def line(self) -> str:
        return SEP.join([self.zh, self.ru, self.type, self.note, "" if self.first is None else str(self.first),
                         ",".join(self.aliases), "" if self.status == CURRENT else self.status,
                         "core" if self.core else ""]).rstrip(" |")


def parse_line(raw: str) -> Entry:
    f = [x.strip() for x in raw.split("|")]
    if len(f) < 3 or len(f) > 8 or not f[0] or not f[1]:
        raise TermbaseError(f"bad termbase line: {raw[:80]!r}")
    f += [""] * (8 - len(f))
    zh, ru, typ, note, first, aliases, status, core = f
    if typ not in TYPES:
        raise TermbaseError(f"unknown type {typ!r}: {raw[:80]!r}")
    if status not in ("", CURRENT, OBSOLETE) or core not in ("", "core"):
        raise TermbaseError(f"bad status/core: {raw[:80]!r}")
    if first and not first.isdigit():
        raise TermbaseError(f"bad first chapter: {raw[:80]!r}")
    return Entry(zh, ru, typ, note, int(first) if first else None,
                 tuple(a.strip() for a in aliases.split(",") if a.strip()), status or CURRENT, core == "core")


class Termbase:
    def __init__(self, entries: list[Entry] | None = None):
        self.entries: list[Entry] = list(entries or [])

    @classmethod
    def load(cls, path: Path | str) -> "Termbase":
        path = Path(path)
        if not path.exists():
            return cls()
        out = []
        for n, ln in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if ln.strip() and not ln.lstrip().startswith("#"):
                try:
                    out.append(parse_line(ln))
                except TermbaseError as e:
                    raise TermbaseError(f"{path}:{n}: {e}") from e
        seen: dict[str, str] = {}
        for e in out:
            for k in (e.zh, *e.aliases):
                if len(k) < 2:
                    raise TermbaseError(f"{path}: single-character key {k!r} (entry {e.zh})")
                if seen.setdefault(k, e.zh) != e.zh:
                    raise TermbaseError(f"{path}: key {k!r} is shared by {seen[k]} and {e.zh}")
        return cls(out)

    def core(self) -> list[Entry]:
        return [e for e in self.entries if e.core and e.status == CURRENT]

    def keys(self) -> set[str]:
        return {k for e in self.entries for k in (e.zh, *e.aliases)}

    def find(self, text: str) -> list[Entry]:
        """Non-core current entries whose zh or alias occurs in text; longest match first, no single-char keys."""
        index: dict[str, Entry] = {}
        for e in self.entries:
            if e.status == CURRENT:
                for k in (e.zh, *e.aliases):
                    if len(k) > 1:
                        index.setdefault(k, e)
        by_first: dict[str, list[str]] = {}
        for k in sorted(index, key=len, reverse=True):
            by_first.setdefault(k[0], []).append(k)
        found: list[Entry] = []
        i = 0
        while i < len(text):
            k = next((k for k in by_first.get(text[i], ()) if text.startswith(k, i)), None)
            if k is None:
                i += 1
                continue
            if index[k] not in found:
                found.append(index[k])
            i += len(k)
        return [e for e in found if not e.core]

    def glossary(self, text: str) -> str:
        """`<glossary>` block: core first (stable), then entries found in text. Empty string when nothing."""
        lines = [f"{e.zh} — {e.ru}" + (f" — {e.note}" if e.note else "") for e in self.core() + self.find(text)]
        return "<glossary>\n" + "\n".join(lines) + "\n</glossary>\n\n" if lines else ""


def filter_new_terms(lines: list[str], original: str, first: int) -> list[Entry]:
    """Keep `zh — ru — type — note` lines: zh in the глава's original, not single-char, type in TYPES."""
    out = []
    for ln in lines:
        p = [x.strip() for x in ln.split(" — ", 3)]
        if len(p) < 3 or "|" in ln:
            continue
        zh, ru, typ = p[:3]
        if len(zh) < 2 or not ru or typ not in TYPES or zh not in original:
            continue
        out.append(Entry(zh, ru, typ, p[3] if len(p) > 3 else "", first))
    return out


def merge(tb: Termbase, candidates: list[Entry]) -> tuple[list[Entry], list[tuple[str, str, str]]]:
    """Add candidates not yet known (the first variant is fixed). Returns (added, queued).

    A candidate whose ru is already taken by another entry is only queued for the арбитр and not added, as
    `(zh, text, kind)`: kind `alias` when its zh contains, or is contained in, a key of that entry (a suspected
    alias of the same thing), else `collision` (two different things with one ru).
    """
    added, queued = [], []
    for c in candidates:
        if c.zh in tb.keys():
            continue
        taken = next((e for e in tb.entries if e.ru == c.ru), None)
        if taken:
            alias = any(k in c.zh or c.zh in k for k in (taken.zh, *taken.aliases))
            note = f"suspected alias of {taken.zh}" if alias else f"ru already used for {taken.zh}"
            queued.append((c.zh, f"{c.zh} — {c.ru} ({note})", "alias" if alias else "collision"))
            continue
        tb.entries.append(c)
        added.append(c)
    return added, queued


def append_lines(path: Path | str, lines: list[str]) -> None:
    """Append lines to a text file, keeping a newline boundary; no-op for an empty list."""
    if not lines:
        return
    path = Path(path)
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if old and not old.endswith("\n"):
        old += "\n"
    path.write_text(old + "\n".join(lines) + "\n", encoding="utf-8")


def queue_line(chapter: int, kind: str, text: str) -> str:
    return SEP.join([f"{chapter:04d}", kind, text.replace("|", "/")])


def read_queue(path: Path | str) -> list[tuple[int, str, str]]:
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            f = [x.strip() for x in ln.split("|", 2)]
            if len(f) < 3 or not f[0].isdigit():
                raise TermbaseError(f"{path}: bad queue line {ln[:80]!r}")
            rows.append((int(f[0]), f[1], f[2]))
    return rows


def supersede(tb: Termbase, zh: str, new_ru: str) -> tuple[Entry, Entry, Entry] | None:
    """A variant change in memory: the current entry with this zh becomes `устаревший` (and not core) and a
    new current entry with `new_ru` is appended (same type, note, first chapter, aliases, core).
    Returns (before, old, new), or None when no current entry has this zh."""
    old = next((e for e in tb.entries if e.zh == zh and e.status == CURRENT), None)
    if old is None:
        return None
    before = Entry(**vars(old))
    new = Entry(old.zh, new_ru, old.type, old.note, old.first, old.aliases, CURRENT, old.core)
    old.status, old.core = OBSOLETE, False
    tb.entries.append(new)
    return before, old, new


def rewrite_text(text: str, before: Entry, old: Entry, new: Entry) -> str:
    """The file text after `supersede`: the line of `before` is replaced in place by `old`, `new` is appended.
    Comments, blank lines and hand edits elsewhere survive."""
    out, hit = [], False
    for ln in text.splitlines():
        if not hit and ln.strip() and not ln.lstrip().startswith("#"):
            try:
                if parse_line(ln) == before:
                    ln, hit = old.line(), True
            except TermbaseError:
                pass
        out.append(ln)
    if not hit:
        raise TermbaseError(f"line of {before.zh} not found in the termbase file")
    return "\n".join(out + [new.line()]) + "\n"
