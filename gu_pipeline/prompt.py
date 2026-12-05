"""Prompt builder: the user message per step, stable part first (cache prefix).

Role instructions are not part of the message; they go to `model_instructions_file`.
"""

from __future__ import annotations

from . import mirror
from .corpus import Chapter
from .mechanics import _MARK
from .termbase import Termbase


TAIL_PARAGRAPHS = 2


def tail(previous: tuple[Chapter, str]) -> str:
    """Last paragraphs of the previous глава: оригинал and the committed translation (no footnotes)."""
    ch, translation = previous
    blocks = [b.strip() for b in translation.split("\n\n")[1:]]  # drop the `## Глава` heading
    paras = [_MARK.sub("", b) for b in blocks if b and not b.startswith("[^")]
    return ("<previous_chapter>\n" + "\n".join(ch.paragraphs[-TAIL_PARAGRAPHS:]) + "\n---\n"
            + "\n".join(paras[-TAIL_PARAGRAPHS:]) + "\n</previous_chapter>\n\n")


def translator(style: str, chapters: list[Chapter], previous: tuple[Chapter, str] | None = None,
               termbase: Termbase | None = None) -> str:
    """`style.md` and `<glossary>` (core, then the terms found in the пачка) first, then the tail of the
    previous глава (if any), then the глав in mirror form."""
    text = "\n".join(c.title + "\n" + "\n".join(c.paragraphs) for c in chapters)
    glossary = termbase.glossary(text) if termbase else ""
    return style.rstrip() + "\n\n" + glossary + (tail(previous) if previous else "") + mirror.render(chapters)
