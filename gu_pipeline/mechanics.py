"""Mechanics: exact text cleanup done in code (ё->е, title, `[n]` removal, footnote renumbering)."""

from __future__ import annotations

import re

from .mirror import ParsedChapter

_MARK = re.compile(r"\[\^(\d+)\]")


def _yo(s: str) -> str:
    return s.replace("ё", "е").replace("Ё", "Е")


def render_md(number: int, ch: ParsedChapter) -> str:
    """Markdown of an accepted глава: `## Глава N. <title>`, paragraphs, renumbered footnotes."""
    notes = dict(ch.notes)
    order: dict[int, int] = {}  # old footnote number -> new, in order of first use

    def mark(m: re.Match) -> str:
        k = int(m.group(1))
        if k not in notes:
            return ""  # orphan mark
        order.setdefault(k, len(order) + 1)
        return f"[^{order[k]}]"

    paras = [_MARK.sub(mark, _yo(t)) for _, t in sorted(ch.paragraphs)]
    parts = [f"## Глава {number}. {_yo(ch.title)}", *paras]
    parts += [f"[^{new}]: {_yo(notes[old])}" for old, new in order.items()]
    return "\n\n".join(parts) + "\n"
