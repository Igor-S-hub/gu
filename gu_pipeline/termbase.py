from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

TYPES = ("персонаж", "организация", "место", "гу", "приём", "понятие", "существо",
         "титул/прозвище", "предмет", "произведение")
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

    def line(self) -> str:
        return SEP.join([self.zh, self.ru, self.type, self.note, "" if self.first is None else str(self.first),
                         ",".join(self.aliases), "" if self.status == CURRENT else self.status]).rstrip(" |")


# An eighth field is the old `core` flag (gu-pipeline/13): it is read and ignored, and dropped when the line is rewritten.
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
                 tuple(a.strip() for a in aliases.split(",") if a.strip()), status or CURRENT)


# The термбаза holds no ё, like the translated text. Only ru and note are folded: zh and aliases are Chinese, and the
# type is a fixed vocabulary word that keeps its ё («приём»).
def fold_yo(s: str) -> str:
    return s.replace("ё", "е").replace("Ё", "Е")


def fold_entry(e: Entry) -> Entry:
    return replace(e, ru=fold_yo(e.ru), note=fold_yo(e.note))


# Shared parts that name only a category say nothing about a series.
GENERIC_PARTS = frozenset({"蛊", "仙蛊", "蛊虫", "家族", "部族", "一族", "上人", "仙子", "福地", "大仙"})
SIBLINGS_PER_ENTRY, SIBLINGS_TOTAL = 3, 40


def _stem(zh: str) -> str:
    return zh.removesuffix("仙蛊").removesuffix("蛊") if len(zh) > 2 else zh


# Entries a and b are series siblings when (1) a key of one is the other's key minus a trailing 蛊/仙蛊, or its suffix
# (心意 -> 心意蛊; 楼主令 -> 一角楼主令 when 3+ hanzi), or (2) their zh, stripped of a trailing 蛊/仙蛊, share a common suffix
# (玄冰 in 万载玄冰 / 极寒玄冰, 角楼主令 in 一角楼主令 / 二角楼主令) of >= 4 hanzi, or of 2-3 hanzi when that is itself
# the stem of a current 蛊 key (玄冰 <- 玄冰蛊): bare 2-hanzi suffixes like 老祖 or 洞天 would link unrelated entries.
# The shared part must not be a generic category word.
def _related(a: Entry, b: Entry, stems: frozenset[str] = frozenset()) -> bool:
    for x in (a.zh, *a.aliases):
        for y in (b.zh, *b.aliases):
            short, long_ = sorted((x, y), key=len)
            if (len(short) >= 2 and short not in GENERIC_PARTS
                    and (long_ in (short + "蛊", short + "仙蛊") or (len(short) >= 3 and long_.endswith(short)))):
                return True
    sa, sb = _stem(a.zh), _stem(b.zh)
    n = 0
    while n < min(len(sa), len(sb)) and sa[-1 - n] == sb[-1 - n]:
        n += 1
    return n >= 2 and sa[-n:] not in GENERIC_PARTS and (n >= 4 or sa[-n:] in stems)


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

    def keys(self) -> set[str]:
        return {k for e in self.entries for k in (e.zh, *e.aliases)}

    # A function yielding the current entry of every key occurrence: longest match first, left to right.
    def matcher(self):
        index: dict[str, Entry] = {}
        for e in self.entries:
            if e.status == CURRENT:
                for k in (e.zh, *e.aliases):
                    if len(k) > 1:
                        index.setdefault(k, e)
        by_first: dict[str, list[str]] = {}
        for k in sorted(index, key=len, reverse=True):
            by_first.setdefault(k[0], []).append(k)

        def hits(text: str):
            i = 0
            while i < len(text):
                k = next((k for k in by_first.get(text[i], ()) if text.startswith(k, i)), None)
                if k is None:
                    i += 1
                    continue
                yield index[k]
                i += len(k)
        return hits

    def find(self, text: str) -> list[Entry]:
        found: list[Entry] = []
        for e in self.matcher()(text):
            if e not in found:
                found.append(e)
        return found

    # Series siblings of the found entries: current entries not found and not in the ядро that share a series with a
    # found one, so a new coinage sees its neighbours (心意 -> 心意蛊, 万载玄冰 -> 极寒玄冰, 一角楼主令 -> 二角楼主令).
    def siblings(self, found: list[Entry], skip: list[Entry]) -> list[Entry]:
        taken = {id(e) for e in [*found, *skip]}
        stems = frozenset(k.removesuffix("仙蛊").removesuffix("蛊") for e in self.entries if e.status == CURRENT
                          for k in (e.zh, *e.aliases) if k.endswith("蛊"))
        out: list[Entry] = []
        for f in found:
            near = [e for e in self.entries if e.status == CURRENT and id(e) not in taken and _related(f, e, stems)]
            near.sort(key=lambda e: abs((e.first if e.first is not None else 10**6) - (f.first or 0)))
            for e in near[:SIBLINGS_PER_ENTRY]:
                taken.add(id(e))
                out.append(e)
            if len(out) >= SIBLINGS_TOTAL:
                break
        return out[:SIBLINGS_TOTAL]

    # The ядро comes first, so `style.md` + ядро is a byte-identical prefix for every пачка of a volume; the
    # siblings follow the found entries and only vary the tail.
    def glossary(self, text: str, core: list[Entry] = ()) -> str:
        found = [e for e in self.find(text) if not any(e is c for c in core)]
        shown = [*core, *found, *self.siblings(found, list(core))]
        lines = [f"{e.zh} — {e.ru}" + (f" — {e.note}" if e.note else "") for e in shown]
        return "<glossary>\n" + "\n".join(lines) + "\n</glossary>\n\n" if lines else ""


# The ядро of a volume (gu-pipeline/13): the `size` current entries whose zh or an alias occurs in the most глав
# of the volume; ties go to the higher total count, then to termbase order. Returns (entry, глав, total).
def rank_core(tb: Termbase, chapters: list, size: int) -> list[tuple[Entry, int, int]]:
    hits = tb.matcher()
    in_chapters: dict[int, int] = {}
    total: dict[int, int] = {}
    for ch in chapters:
        seen = set()
        for e in hits(ch.title + "\n" + "\n".join(ch.paragraphs)):
            total[id(e)] = total.get(id(e), 0) + 1
            seen.add(id(e))
        for i in seen:
            in_chapters[i] = in_chapters.get(i, 0) + 1
    order = {id(e): n for n, e in enumerate(tb.entries)}
    ranked = sorted((e for e in tb.entries if id(e) in in_chapters),
                    key=lambda e: (-in_chapters[id(e)], -total[id(e)], order[id(e)]))
    return [(e, in_chapters[id(e)], total[id(e)]) for e in ranked[:size]]


# core.txt: `<volume> | <zh>` per line, written at the first пачка of the volume and kept for the whole volume.
# A volume with an empty ядро is stored as `<volume> |`, so a term added later in the volume does not enter it.
CORE_FILE = "core.txt"


def read_core(path: Path | str) -> dict[int, list[str]]:
    path = Path(path)
    out: dict[int, list[str]] = {}
    if not path.exists():
        return out
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip() and not ln.lstrip().startswith("#"):
            f = [x.strip() for x in ln.split("|")]
            if len(f) != 2 or not f[0].isdigit():
                raise TermbaseError(f"{path}: bad ядро line {ln[:80]!r}")
            out.setdefault(int(f[0]), []).extend([f[1]] if f[1] else [])
    return out


def core_lines(volume: int, entries: list[Entry]) -> str:
    return "".join(f"{volume}{SEP}{e.zh}\n" for e in entries) or f"{volume} |\n"


# The stored ядро of the volume, or a fresh one plus the new core.txt text to commit with the пачка.
def volume_core(tb: Termbase, path: Path | str, chapters: list, volume: int,
                size: int) -> tuple[list[Entry], str | None]:
    path = Path(path)
    stored = read_core(path)
    if volume in stored:
        return resolve_core(tb, stored[volume]), None
    core = [e for e, _, _ in rank_core(tb, [c for c in chapters if c.volume == volume], size)]
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    return core, (old if not old or old.endswith("\n") else old + "\n") + core_lines(volume, core)


# A stored zh resolves to its current entry, so an арбитр change of variant reaches the ядро.
def resolve_core(tb: Termbase, zhs: list[str]) -> list[Entry]:
    out = []
    for zh in zhs:
        e = next((e for e in tb.entries if e.zh == zh and e.status == CURRENT), None)
        if e is not None:
            out.append(e)
    return out


def filter_new_terms(terms: list[tuple[str, str, str, str]], original: str, first: int) -> list[Entry]:
    return [Entry(zh, ru, typ, note, first) for zh, ru, typ, note in terms
            if len(zh) >= 2 and typ in TYPES and zh in original]


# Aliases from the переводчик are merged without the арбитр, like new terms: the first claim is fixed.
def merge_aliases(tb: Termbase, aliases: list[tuple[str, str]], original: str) -> list[tuple[Entry, Entry]]:
    changed: list[tuple[Entry, Entry]] = []
    for alias, zh in aliases:
        entry = next((e for e in tb.entries if e.status == CURRENT and zh in (e.zh, *e.aliases)), None)
        if entry is None or len(alias) < 2 or alias not in original or alias in tb.keys():
            continue
        before = Entry(**vars(entry))
        entry.aliases = (*entry.aliases, alias)
        if not any(after is entry for _, after in changed):
            changed.append((before, entry))
    return changed


# The identity of a ru variant: ignores case, ё, whitespace runs, quotes and punctuation. The hyphen stays, because
# the lemma tokenizer reads «мотылек-нищий» as one word and «мотылек нищий» as two.
def ru_key(ru: str) -> str:
    kept = "".join(ch if ch == "-" or ch.isalnum() else " " for ch in ru.casefold().replace("ё", "е"))
    return " ".join(kept.split())


def objection_problem(tb: Termbase, zh: str, ru: str) -> str | None:
    entry = next((e for e in tb.entries if e.status == CURRENT and zh in (e.zh, *e.aliases)), None)
    if entry is None:
        return f"{zh} is not a current termbase key"
    if ru == entry.ru:
        return f"proposed ru equals the current one ({ru})"
    return None


# How many chapters before a given one contain a zh. Texts are joined once, on first use, so a batch with a few
# new candidates costs one pass over the corpus each, not a rebuild of the texts.
class Occurrences:
    def __init__(self, chapters: list, threshold: int):
        self.chapters, self.threshold = chapters, threshold
        self._texts: list[tuple[int, str]] | None = None

    def count(self, zh: str, before: int) -> int:
        if self._texts is None:
            self._texts = [(c.global_number, c.title + "\n" + "\n".join(c.paragraphs)) for c in self.chapters]
        return sum(1 for g, t in self._texts if g < before and zh in t)


# The first variant is fixed. A candidate whose ru is taken by another entry is added and also queued for the арбитр
# (gu-translation/06): kind `alias` when its zh overlaps a key of that entry, else `collision`. Being a key, it is
# not queued again from later chapters. A candidate whose zh already fills `common.threshold` earlier chapters is a
# common word (特意, 天气): it is added too and queued as `common_word` for a примечание.
def merge(tb: Termbase, candidates: list[Entry], common: Occurrences | None = None,
          ) -> tuple[list[Entry], list[tuple[str, str, str]]]:
    added, queued = [], []
    for c in candidates:
        if c.zh in tb.keys():
            continue
        c = fold_entry(c)
        key = ru_key(c.ru)  # a punctuation-only variant has an empty key, which identifies nothing
        taken = next((e for e in tb.entries if key and ru_key(e.ru) == key), None)
        if taken:
            alias = any(k in c.zh or c.zh in k for k in (taken.zh, *taken.aliases))
            note = f"suspected alias of {taken.zh}" if alias else f"ru already used for {taken.zh}"
            queued.append((c.zh, f"{c.zh} — {c.ru} ({note})", "alias" if alias else "collision"))
        if common and c.first is not None:
            k = common.count(c.zh, c.first)
            if k >= common.threshold:
                queued.append((c.zh, common_word_text(c.zh, c.ru, k), "common_word"))
        tb.entries.append(c)
        added.append(c)
    return added, queued


NOTE_MARK = "термин только когда"


# Current entries that already read as common words and have no such примечание yet: (entry, K), K descending.
def common_words(tb: Termbase, chapters: list, threshold: int) -> list[tuple[Entry, int]]:
    occ = Occurrences(chapters, threshold)
    hits = [(e, occ.count(e.zh, e.first)) for e in tb.entries
            if e.status == CURRENT and e.first is not None and not e.note.startswith(NOTE_MARK)]
    return sorted(((e, k) for e, k in hits if k >= threshold), key=lambda t: -t[1])


def common_word_text(zh: str, ru: str, k: int) -> str:
    return f"{zh} — {ru} (common word: in {k} chapters before its first)"


def queue_line(chapter: int, kind: str, text: str) -> str:
    return SEP.join([f"{chapter:04d}", kind, text.replace("|", "/")])


def append_queue(old: str, lines: list[str]) -> str:
    """The queue file text with lines appended."""
    return (old if not old or old.endswith("\n") else old + "\n") + "\n".join(lines) + "\n"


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
    old = next((e for e in tb.entries if e.zh == zh and e.status == CURRENT), None)
    if old is None:
        return None
    before = Entry(**vars(old))
    new = replace(old, ru=fold_yo(new_ru), status=CURRENT)
    old.status = OBSOLETE
    tb.entries.append(new)
    return before, old, new


# In place, so comments and hand edits elsewhere in the file survive.
def replace_line(text: str, before: Entry, after: Entry) -> str:
    out, hit = [], False
    for ln in text.splitlines():
        if not hit and ln.strip() and not ln.lstrip().startswith("#"):
            try:
                if parse_line(ln) == before:
                    ln, hit = after.line(), True
            except TermbaseError:
                pass
        out.append(ln)
    if not hit:
        raise TermbaseError(f"line of {before.zh} not found in the termbase file")
    return "\n".join(out) + "\n"


def rewrite_text(text: str, before: Entry, old: Entry, new: Entry) -> str:
    return replace_line(text, before, old) + new.line() + "\n"


def _fold_line(ln: str) -> str:
    f = ln.split("|")
    return "|".join(fold_yo(x) if i in (1, 3) else x for i, x in enumerate(f))  # ru and note, as fold_entry


def _is_entry(ln: str) -> bool:
    return bool(ln.strip()) and not ln.lstrip().startswith("#")


# Folds ё in the ru and note of every entry line, keeping comments, blank lines and order. The type field keeps its ё
# on purpose («приём» is a fixed vocabulary word). Removes nothing.
def fold_yo_text(text: str) -> str:
    lines = [_fold_line(ln) if _is_entry(ln) else ln for ln in text.splitlines()]
    return "\n".join(lines) + "\n" if lines else ""


# One-off migration: folds ё (fold_yo_text), then drops the obsolete entries that became identical (ru_key) to the
# current entry of the same zh. Returns the removed entries. Only this migration removes anything; seed-check just folds.
def fold_yo_file(path: Path | str) -> list[Entry]:
    path = Path(path)
    original = path.read_text(encoding="utf-8")
    lines = fold_yo_text(original).splitlines()
    parsed = {n: parse_line(ln) for n, ln in enumerate(lines) if _is_entry(ln)}
    current = {e.zh: ru_key(e.ru) for e in parsed.values() if e.status == CURRENT}
    drop = {n for n, e in parsed.items() if e.status == OBSOLETE and current.get(e.zh) == ru_key(e.ru)}
    kept = [ln for n, ln in enumerate(lines) if n not in drop]
    text = "\n".join(kept) + "\n" if kept else ""
    if text != original:
        path.write_text(text, encoding="utf-8")
    return [parsed[n] for n in sorted(drop)]
