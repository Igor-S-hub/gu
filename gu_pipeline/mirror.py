from __future__ import annotations

import re
from dataclasses import dataclass, field

from .corpus import Chapter


class ParseError(ValueError):
    pass


@dataclass
class ParsedChapter:
    id: int
    title: str
    paragraphs: list[tuple[int, str]]
    notes: list[tuple[int, str]] = field(default_factory=list)
    new_terms: list[tuple[str, str, str, str]] = field(default_factory=list)  # zh, ru, type, note
    aliases: list[tuple[str, str]] = field(default_factory=list)  # alias, zh of the entry
    term_objections: list[tuple[str, str, str]] = field(default_factory=list)  # zh, proposed ru, rationale
    # malformed lines of the optional blocks: (check, line). They are dropped and become флаги instead of
    # stopping the run, because losing the whole пачка over a side channel costs more than the line is worth.
    bad: list[tuple[str, str]] = field(default_factory=list)


def render(chapters: list[Chapter]) -> str:
    out = []
    for ch in chapters:
        out.append(f'<chapter id="{ch.global_number:04d}">\n<title>{ch.title}</title>')
        out += [f"[{i}] {p}" for i, p in enumerate(ch.paragraphs, 1)]
        out.append("</chapter>")
    return "\n".join(out) + "\n"


_OPEN = re.compile(r'<chapter id="(\d{4})">$')
_TITLE = re.compile(r"<title>(.*)</title>$")
_PARA = re.compile(r"\[(\d+)\][ \t]*(.*)$")
_NOTE = re.compile(r"\[\^(\d+)\]:[ \t]*(.+)$")
_MARK = re.compile(r"\[\^\d+\]")
_DASH = " — "
_ALIAS = "алиас: "


def parse_paragraphs(text: str) -> dict[int, str]:
    out: dict[int, str] = {}
    for ln in text.strip().splitlines():
        if not ln.strip():
            continue
        p = _PARA.match(ln.strip())
        if not p or int(p.group(1)) in out or not p.group(2).strip():
            raise ParseError(f"bad правка line {ln[:60]!r}")
        out[int(p.group(1))] = p.group(2).strip()
    if not out:
        raise ParseError("empty правка answer")
    return out


_BLOCKS = ("notes", "new_terms", "term_objections")


def _term_line(ch: ParsedChapter, ln: str) -> None:
    f = [x.strip() for x in ln.split(_DASH, 3)]  # the note may itself contain dashes
    if ln.endswith("—") or "|" in ln:  # "|" separates termbase fields
        ch.bad.append(("bad_term_line", ln))
    elif len(f) >= 2 and f[1].startswith(_ALIAS):
        alias, zh = f[0], f[1][len(_ALIAS):].strip()
        if len(f) == 2 and alias and zh and "," not in alias + zh:  # "," separates termbase aliases
            ch.aliases.append((alias, zh))
        else:
            ch.bad.append(("bad_term_line", ln))
    elif len(f) in (3, 4) and all(f):
        ch.new_terms.append((f[0], f[1], f[2], f[3] if len(f) == 4 else ""))
    else:
        ch.bad.append(("bad_term_line", ln))


def _objection_line(ch: ParsedChapter, ln: str) -> None:
    f = [x.strip() for x in ln.split(_DASH, 2)]
    if len(f) == 3 and all(f):
        ch.term_objections.append((f[0], f[1], f[2]))
    else:
        ch.bad.append(("bad_objection_line", ln))


def _note_line(ch: ParsedChapter, ln: str) -> None:
    n = _NOTE.match(ln)
    if n and all(k != int(n.group(1)) for k, _ in ch.notes):
        ch.notes.append((int(n.group(1)), n.group(2).strip()))
    else:
        ch.bad.append(("bad_note", ln))


def parse(text: str) -> list[ParsedChapter]:
    lines = [ln.rstrip() for ln in text.strip().splitlines()]
    chapters: list[ParsedChapter] = []
    i = 0
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        m = _OPEN.match(lines[i])
        if not m:
            raise ParseError(f"line {i + 1}: expected <chapter id=\"NNNN\">, got {lines[i][:60]!r}")
        cid = m.group(1)
        i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        t = _TITLE.match(lines[i]) if i < len(lines) else None
        title = _MARK.sub("", t.group(1)).strip() if t else ""
        if not title:
            raise ParseError(f"chapter {cid}: missing or empty <title>")
        ch = ParsedChapter(int(cid), title, [])
        if title != t.group(1).strip():
            ch.bad.append(("bad_note", f"footnote mark in <title>: {t.group(1).strip()}"))
        i += 1
        seen: list[str] = []
        block: str | None = None
        while True:
            if i >= len(lines):
                raise ParseError(f"chapter {cid}: not closed")
            ln = lines[i]
            i += 1
            if not ln.strip():
                continue
            if block is None:
                if ln == "</chapter>":
                    break
                b = re.fullmatch(r"<(\w+)>", ln)
                if b and b.group(1) in _BLOCKS and b.group(1) not in seen:
                    block = b.group(1)
                    seen.append(block)
                    continue
                p = _PARA.match(ln)
                if p and not seen:
                    ch.paragraphs.append((int(p.group(1)), p.group(2).strip()))
                    continue
                raise ParseError(f"chapter {cid}: unexpected line {ln[:60]!r}")
            if ln == f"</{block}>":
                block = None
            elif block == "notes":
                _note_line(ch, ln.strip())
            elif block == "new_terms":
                _term_line(ch, ln.strip())
            else:
                _objection_line(ch, ln.strip())
        chapters.append(ch)
    if not chapters:
        raise ParseError("no <chapter> blocks")
    return chapters
