"""Prompt builder: the user message per step, stable part first (cache prefix).

Role instructions are not part of the message; they go to `model_instructions_file`.
"""

from __future__ import annotations

from . import mirror
from .card import Card, Row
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
               termbase: Termbase | None = None, card: Card | None = None) -> str:
    """`style.md` and `<glossary>` (core, then the terms found in the пачка) first, then the `<card>` (plot and
    the rows of the characters found in the пачка), the tail of the previous глава (if any), then the глав
    in mirror form."""
    text = original_text(chapters)
    glossary = termbase.glossary(text) if termbase else ""
    cards = card.block(card.find(text)) if card else ""
    return (style.rstrip() + "\n\n" + glossary + cards + (tail(previous) if previous else "")
            + mirror.render(chapters))


def original_text(chapters: list[Chapter]) -> str:
    return "\n".join(c.title + "\n" + "\n".join(c.paragraphs) for c in chapters)


def chronicler(card: Card, rows: list[Row], chapters: list[Chapter], parsed: list[mirror.ParsedChapter]) -> str:
    """`<card>` (the current plot and the found rows) first, then each глава with its оригинал and translation.
    The answer format is described in `card.py` (`<plot>` and `<characters>`)."""
    ru = {p.id: dict(p.paragraphs) for p in parsed}
    out = card.block(rows)
    for ch in chapters:
        out += f'<chapter id="{ch.global_number:04d}">\n<original>\n' + ch.title + "\n"
        out += "\n".join(ch.paragraphs) + "\n</original>\n<translation>\n"
        out += "\n".join(t for _, t in sorted(ru[ch.global_number].items())) + "\n</translation>\n</chapter>\n"
    return out


def plot_shrink(plot: str, limit: int) -> str:
    """The plot to shorten. The answer: only the shortened plot text."""
    return f"Shorten the plot to at most {limit} tokens. Answer with the shortened plot only.\n\n<plot>\n{plot}\n</plot>\n"


NEIGHBOURS = 1


def pravka(style: str, termbase: Termbase, chapter: Chapter, parsed: mirror.ParsedChapter,
           remarks: list[tuple[int, str]]) -> str:
    """`style.md` and `<glossary>` first, then the remarks `[n] ...` and the оригинал + translation of the
    paragraphs to fix and their ±NEIGHBOURS neighbours. The answer: only the corrected `[n]` paragraphs."""
    bad = {n for n, _ in remarks}
    show = sorted({m for n in bad for m in range(n - NEIGHBOURS, n + NEIGHBOURS + 1)
                   if 1 <= m <= len(chapter.paragraphs)})
    ru = dict(parsed.paragraphs)
    glossary = termbase.glossary("\n".join(chapter.paragraphs[m - 1] for m in show))
    return (style.rstrip() + "\n\n" + glossary
            + "<remarks>\n" + "\n".join(f"[{n}] {t}" for n, t in remarks) + "\n</remarks>\n\n"
            + f'<chapter id="{chapter.global_number:04d}">\n'
            + "".join(f"<paragraph n=\"{m}\">\n<original>{chapter.paragraphs[m - 1]}</original>\n"
                      f"<translation>[{m}] {ru.get(m, '')}</translation>\n</paragraph>\n" for m in show)
            + "</chapter>\n")


def arbiter(style: str, items: list[dict]) -> str:
    """`style.md` first, then one `<item id=".." chapter=".." kind="..">` per queued item: its text, the current
    variant(s) and the excerpts (paragraph n of the оригинал and of the translation) pulled by the script.
    The answer format is described in `arbiter.py` (`<decisions>` and `<log>`)."""
    out = style.rstrip() + "\n\n"
    for it in items:
        out += f'<item id="{it["id"]}" chapter="{it["chapter"]:04d}" kind="{it["kind"]}">\n{it["text"]}\n'
        out += "".join(f"current: {c}\n" for c in it["current"])
        out += "".join(f'<excerpt n="{n}">\n<original>{o}</original>\n<translation>{t}</translation>\n</excerpt>\n'
                       for n, o, t in it["excerpts"])
        out += "</item>\n"
    return out


def retropravka(style: str, termbase: Termbase, chapter: Chapter, ru: list[str], zh: str, old: str, new: str,
                bad: list[int]) -> str:
    """`style.md` and `<glossary>` first, then the variant change and the paragraphs with the term (to fix)
    with their ±NEIGHBOURS neighbours as context. The answer: only the corrected `[n]` paragraphs."""
    show = sorted({m for n in bad for m in range(n - NEIGHBOURS, n + NEIGHBOURS + 1)
                   if 1 <= m <= len(chapter.paragraphs)})
    glossary = termbase.glossary("\n".join(chapter.paragraphs[m - 1] for m in show))
    return (style.rstrip() + "\n\n" + glossary
            + f"<change>\n{zh}: replace `{old}` with `{new}` (in any word form), only in the paragraphs to fix: "
            + ", ".join(f"[{n}]" for n in bad) + "\n</change>\n\n"
            + f'<chapter id="{chapter.global_number:04d}">\n'
            + "".join(f"<paragraph n=\"{m}\">\n<original>{chapter.paragraphs[m - 1]}</original>\n"
                      f"<translation>[{m}] {ru[m - 1]}</translation>\n</paragraph>\n" for m in show)
            + "</chapter>\n")


def note_reviewer(style: str, items: list[dict]) -> str:
    """`style.md` first, then one `<note id=".." chapter=".." n="..">` per footnote added since the last run: the
    paragraph of the оригинал (the zh phrase is in it), the translation paragraph with the mark, and the note text.
    The answer format is described in `notes.py` (`<verdicts>` and `<log>`)."""
    out = style.rstrip() + "\n\n"
    for it in items:
        out += (f'<note id="{it["id"]}" chapter="{it["chapter"]:04d}" n="{it["n"]}">\n'
                f'<original>{it["original"]}</original>\n<translation>[{it["n"]}] {it["translation"]}</translation>\n'
                f'<text>{it["text"]}</text>\n</note>\n')
    return out
