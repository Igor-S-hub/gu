from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

PLOT_FILE = "card-plot.txt"
CHARACTERS_FILE = "card-characters.txt"
GENDERS = ("муж", "жен", "?")
SEP = " | "
_CJK = re.compile(r"[㐀-鿿豈-﫿]")
CHARS_PER_TOKEN = 3


class CardError(ValueError):
    pass


def estimate_tokens(text: str) -> int:
    cjk = len(_CJK.findall(text))
    return cjk + math.ceil((len(text) - cjk) / CHARS_PER_TOKEN)


@dataclass(frozen=True)
class Row:
    zh: str
    ru: str
    gender: str = "?"
    gender_chapter: int | None = None
    aliases: tuple[str, ...] = ()
    address: str = ""

    def line(self) -> str:
        # The gender chapter field is always written, even when empty, so a `?` row keeps its 5 fields.
        fields = [self.zh, ",".join(self.aliases), self.ru, self.gender,
                  "" if self.gender_chapter is None else str(self.gender_chapter)]
        return SEP.join(fields + [self.address] if self.address else fields).rstrip()

    def keys(self) -> tuple[str, ...]:
        return (self.zh, *self.aliases)


def parse_row(raw: str) -> Row:
    f = [x.strip() for x in raw.split("|")]
    if len(f) < 4 or len(f) > 6 or not f[0] or not f[2]:  # 4: a `?` row without the gender chapter field
        raise CardError(f"bad character row: {raw[:80]!r}")
    f += [""] * (6 - len(f))
    zh, aliases, ru, gender, chapter, address = f
    if gender not in GENDERS or (chapter and not chapter.isdigit()):
        raise CardError(f"bad gender or gender chapter: {raw[:80]!r}")
    return Row(zh, ru, gender, int(chapter) if chapter else None,
               tuple(a.strip() for a in aliases.split(",") if a.strip()), address)


def _validate(rows: list[Row]) -> None:
    seen: dict[str, int] = {}
    for i, r in enumerate(rows):
        for k in r.keys():
            if len(k) < 2:
                raise CardError(f"single-character key {k!r} (character {r.zh})")
            if seen.setdefault(k, i) != i or r.keys().count(k) > 1:
                raise CardError(f"key {k!r} is used twice (character {r.zh})")


def parse_answer(text: str | None) -> tuple[str, list[Row]]:
    m = re.fullmatch(r"\s*<plot>(.*?)</plot>\s*<characters>(.*?)</characters>\s*", text or "", re.S)
    if not m or not m.group(1).strip():
        raise CardError("answer is empty or not in <plot>/<characters> form")
    rows = [parse_row(ln) for ln in m.group(2).splitlines() if ln.strip()]
    _validate(rows)
    return m.group(1).strip(), rows


@dataclass
class Card:
    # table lines in file order: a Row, or a raw comment/blank string kept as is
    items: list[Row | str] = field(default_factory=list)
    plot: str = ""

    @property
    def rows(self) -> list[Row]:
        return [i for i in self.items if isinstance(i, Row)]

    @classmethod
    def load(cls, root: Path | str) -> "Card":
        root = Path(root)
        plot = (root / PLOT_FILE).read_text(encoding="utf-8").strip() if (root / PLOT_FILE).exists() else ""
        items: list[Row | str] = []
        path = root / CHARACTERS_FILE
        if path.exists():
            for n, ln in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if ln.strip() and not ln.lstrip().startswith("#"):
                    try:
                        items.append(parse_row(ln))
                    except CardError as e:
                        raise CardError(f"{path}:{n}: {e}") from e
                else:
                    items.append(ln)
        card = cls(items, plot)
        try:
            _validate(card.rows)
        except CardError as e:
            raise CardError(f"{path}: {e}") from e
        return card

    def find(self, text: str) -> list[Row]:
        index: dict[str, Row] = {}
        for r in self.rows:
            for k in r.keys():
                if len(k) > 1:
                    index.setdefault(k, r)
        by_first: dict[str, list[str]] = {}
        for k in sorted(index, key=len, reverse=True):
            by_first.setdefault(k[0], []).append(k)
        found: list[Row] = []
        i = 0
        while i < len(text):
            k = next((k for k in by_first.get(text[i], ()) if text.startswith(k, i)), None)
            if k is None:
                i += 1
                continue
            if index[k] not in found:
                found.append(index[k])
            i += len(k)
        return found

    def apply(self, plot: str, changes: list[Row]) -> "Card":
        items = list(self.items)
        for r in changes:
            at = next((i for i, x in enumerate(items) if isinstance(x, Row) and x.zh == r.zh), None)
            if at is None:
                items.append(r)
            else:
                items[at] = r
        new = Card(items, plot)
        _validate(new.rows)
        return new

    def plot_text(self) -> str:
        return self.plot + "\n" if self.plot else ""

    def characters_text(self) -> str:
        return "".join((i.line() if isinstance(i, Row) else i) + "\n" for i in self.items)

    def block(self, rows: list[Row]) -> str:
        if not self.plot and not rows:
            return ""
        out = "<card>\n"
        if self.plot:
            out += "<plot>\n" + self.plot + "\n</plot>\n"
        if rows:
            out += "<characters>\n" + "\n".join(r.line() for r in rows) + "\n</characters>\n"
        return out + "</card>\n\n"
