"""Prompt builder: the user message per step, stable part first (cache prefix).

Role instructions are not part of the message; they go to `model_instructions_file`.
"""

from __future__ import annotations

from . import mirror
from .corpus import Chapter


def translator(style: str, chapters: list[Chapter]) -> str:
    """`style.md` first, then the глав in mirror form."""
    return style.rstrip() + "\n\n" + mirror.render(chapters)
