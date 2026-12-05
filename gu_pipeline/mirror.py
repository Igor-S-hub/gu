"""Mirror: the single contract with the model. Renders the input, parses the answer.

Skeleton (same in both directions; the answer may add the optional blocks):

    <chapter id="0001">
    <title>...</title>
    [1] paragraph
    [2] paragraph
    <notes>            optional: lines `[^k]: text`
    <new_terms>        optional: lines `zh — ru — type — note`
    <term_objections>  optional: non-empty lines
    </chapter>

Parsing never guesses: anything not exact raises ParseError (a hard failure).
Duplicate/missing/empty paragraphs are NOT parse errors; they are kept as-is for the checks.
"""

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
    new_terms: list[str] = field(default_factory=list)
    term_objections: list[str] = field(default_factory=list)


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
def parse_paragraphs(text: str) -> dict[int, str]:
    """A правка answer: only `[n] text` lines (blank lines ignored). Anything else raises ParseError."""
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
        if not t or not t.group(1).strip():
            raise ParseError(f"chapter {cid}: missing or empty <title>")
        ch = ParsedChapter(int(cid), t.group(1).strip(), [])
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
                n = _NOTE.match(ln)
                if not n:
                    raise ParseError(f"chapter {cid}: bad footnote line {ln[:60]!r}")
                ch.notes.append((int(n.group(1)), n.group(2).strip()))
            elif block == "new_terms":
                ch.new_terms.append(ln.strip())
            else:
                ch.term_objections.append(ln.strip())
        chapters.append(ch)
    if not chapters:
        raise ParseError("no <chapter> blocks")
    return chapters
