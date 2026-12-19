from __future__ import annotations

from . import mirror
from .card import Card, Row
from .corpus import Chapter
from .mechanics import _MARK
from .termbase import Entry, Termbase


TAIL_PARAGRAPHS = 2


def tail(previous: tuple[Chapter, str]) -> str:
    ch, translation = previous
    blocks = [b.strip() for b in translation.split("\n\n")[1:]]  # drop the `## Глава` heading
    paras = [_MARK.sub("", b) for b in blocks if b and not b.startswith("[^")]
    return ("<previous_chapter>\n<original>\n" + "\n".join(ch.paragraphs[-TAIL_PARAGRAPHS:])
            + "\n</original>\n<translation>\n" + "\n".join(paras[-TAIL_PARAGRAPHS:])
            + "\n</translation>\n</previous_chapter>\n\n")


# The stable part (style.md, the ядро of the volume in <glossary>) comes first so the cache prefix is reused
# between the calls of a volume.
def translator(style: str, chapters: list[Chapter], previous: tuple[Chapter, str] | None = None,
               termbase: Termbase | None = None, card: Card | None = None, core: list[Entry] = ()) -> str:
    text = original_text(chapters)
    glossary = termbase.glossary(text, core) if termbase else ""
    cards = card.block(card.find(text)) if card else ""
    return (style.rstrip() + "\n\n" + glossary + cards + (tail(previous) if previous else "")
            + mirror.render(chapters))


def original_text(chapters: list[Chapter]) -> str:
    return "\n".join(c.title + "\n" + "\n".join(c.paragraphs) for c in chapters)


def chronicler(card: Card, rows: list[Row], chapters: list[Chapter], parsed: list[mirror.ParsedChapter]) -> str:
    ru = {p.id: dict(p.paragraphs) for p in parsed}
    out = card.block(rows)
    for ch in chapters:
        out += f'<chapter id="{ch.global_number:04d}">\n<original>\n' + ch.title + "\n"
        out += "\n".join(ch.paragraphs) + "\n</original>\n<translation>\n"
        out += "\n".join(t for _, t in sorted(ru[ch.global_number].items())) + "\n</translation>\n</chapter>\n"
    return out


def plot_shrink(plot: str, limit: int) -> str:
    return f"Shorten the plot to at most {limit} tokens. Answer with the shortened plot only.\n\n<plot>\n{plot}\n</plot>\n"


NEIGHBOURS = 1


def pravka(style: str, termbase: Termbase, chapter: Chapter, parsed: mirror.ParsedChapter,
           remarks: list[tuple[int, str]], core: list[Entry] = ()) -> str:
    bad = {n for n, _ in remarks}
    show = sorted({m for n in bad for m in range(n - NEIGHBOURS, n + NEIGHBOURS + 1)
                   if 1 <= m <= len(chapter.paragraphs)})
    ru = dict(parsed.paragraphs)
    glossary = termbase.glossary("\n".join(chapter.paragraphs[m - 1] for m in show), core)
    return (style.rstrip() + "\n\n" + glossary
            + "<remarks>\n" + "\n".join(f"[{n}] {t}" for n, t in remarks) + "\n</remarks>\n\n"
            + f'<chapter id="{chapter.global_number:04d}">\n'
            + "".join(f"<paragraph n=\"{m}\">\n<original>{chapter.paragraphs[m - 1]}</original>\n"
                      f"<translation>[{m}] {ru.get(m, '')}</translation>\n</paragraph>\n" for m in show)
            + "</chapter>\n")


def arbiter(style: str, items: list[dict]) -> str:
    out = style.rstrip() + "\n\n"
    for it in items:
        out += f'<item id="{it["id"]}" chapter="{it["chapter"]:04d}" kind="{it["kind"]}">\n{it["text"]}\n'
        out += "".join(f"current: {c}\n" for c in it["current"])
        taken = it.get("taken")
        if taken:
            out += f"taken: {taken['line']}\n"
        out += "".join(f'<excerpt n="{n}">\n<original>{o}</original>\n<translation>{t}</translation>\n</excerpt>\n'
                       for n, o, t in it["excerpts"])
        if taken:
            out += "".join(f'<excerpt of="{taken["zh"]}" chapter="{taken["chapter"]:04d}" n="{n}">\n<original>{o}</original>\n'
                           f'<translation>{t}</translation>\n</excerpt>\n' for n, o, t in taken["excerpts"])
        out += "".join(f'<excerpt of="early" chapter="{g:04d}" n="{n}">\n<original>{o}</original>\n'
                       f'<translation>{t}</translation>\n</excerpt>\n' for g, n, o, t in it.get("early", []))
        out += "</item>\n"
    return out


def retropravka(style: str, termbase: Termbase, chapter: Chapter, ru: list[str], zh: str, old: str, new: str,
                bad: list[int], core: list[Entry] = ()) -> str:
    show = sorted({m for n in bad for m in range(n - NEIGHBOURS, n + NEIGHBOURS + 1)
                   if 1 <= m <= len(chapter.paragraphs)})
    glossary = termbase.glossary("\n".join(chapter.paragraphs[m - 1] for m in show), core)
    return (style.rstrip() + "\n\n" + glossary
            + f"<change>\n{zh}: replace `{old}` with `{new}` (in any word form), only in the paragraphs to fix: "
            + ", ".join(f"[{n}]" for n in bad) + "\n</change>\n\n"
            + f'<chapter id="{chapter.global_number:04d}">\n'
            + "".join(f"<paragraph n=\"{m}\">\n<original>{chapter.paragraphs[m - 1]}</original>\n"
                      f"<translation>[{m}] {ru[m - 1]}</translation>\n</paragraph>\n" for m in show)
            + "</chapter>\n")


# The termbase entries of paragraph n come first inside a note, as in pravka: the same builder, no volume core.
def note_reviewer(style: str, items: list[dict], termbase: Termbase | None = None) -> str:
    out = style.rstrip() + "\n\n"
    for it in items:
        glossary = termbase.glossary(it["original"], ()).rstrip("\n") if termbase else ""
        glossary += "\n" if glossary else ""
        out += (f'<note id="{it["id"]}" chapter="{it["chapter"]:04d}" n="{it["n"]}" mark="{it["mark"]}">\n' + glossary +
                f'<original>{it["original"]}</original>\n<translation>[{it["n"]}] {it["translation"]}</translation>\n'
                f'<text>{it["text"]}</text>\n</note>\n')
    return out
