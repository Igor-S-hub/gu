"""Hard checks. Return findings, never call the model. A finding must be a real defect."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import re

from .corpus import HANZI, Chapter
from .mirror import ParsedChapter

# Chinese characters plus CJK punctuation (U+3000-303F) and fullwidth forms (U+FF00-FFEF).
CJK = re.compile(HANZI.pattern[:-1] + r"\u3000-\u303f\uff00-\uffef]")


@dataclass(frozen=True)
class Finding:
    check: str
    chapter: int | None
    detail: str = ""


def hard(parsed: list[ParsedChapter], expected: list[Chapter]) -> list[Finding]:
    out: list[Finding] = []
    got = Counter(c.id for c in parsed)
    want = {c.global_number: c for c in expected}
    for gid in want:
        if got[gid] == 0:
            out.append(Finding("chapter_missing", gid))
    for gid, k in got.items():
        if gid not in want:
            out.append(Finding("chapter_unexpected", gid))
        elif k > 1:
            out.append(Finding("chapter_duplicated", gid))
    for c in parsed:
        ref = want.get(c.id)
        if ref is None or got[c.id] > 1:
            continue
        if CJK.search(c.title):
            out.append(Finding("cjk_in_title", c.id, c.title[:60]))
        counts = Counter(n for n, _ in c.paragraphs)
        for n in range(1, len(ref.paragraphs) + 1):
            if counts[n] == 0:
                out.append(Finding("paragraph_missing", c.id, f"[{n}]"))
        for n, k in sorted(counts.items()):
            if n < 1 or n > len(ref.paragraphs):
                out.append(Finding("paragraph_unexpected", c.id, f"[{n}]"))
            elif k > 1:
                out.append(Finding("paragraph_duplicated", c.id, f"[{n}]"))
        for n, text in c.paragraphs:
            if not text.strip():
                out.append(Finding("paragraph_empty", c.id, f"[{n}]"))
            elif CJK.search(text):  # footnotes (c.notes) are exempt
                out.append(Finding("cjk_in_paragraph", c.id, f"[{n}] {text[:60]}"))
    return out
