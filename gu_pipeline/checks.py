from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import re

from .corpus import HANZI, Chapter
from .mirror import ParsedChapter
from .termbase import CURRENT, OBSOLETE, Entry, Termbase

# Chinese characters plus CJK punctuation (U+3000-303F) and fullwidth forms (U+FF00-FFEF).
CJK = re.compile(HANZI.pattern[:-1] + r"\u3000-\u303f\uff00-\uffef]")


@dataclass(frozen=True)
class Finding:
    check: str
    chapter: int | None
    detail: str = ""


# A hard finding stops the run, so it must never be a false positive.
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


MAX_FOOTNOTES = 10
MAX_MISSING_PARAGRAPHS = 5  # term_missing remarks per entry: the first paragraphs where the term occurs
_WORD = re.compile(r"[\w-]+")
_MARK = re.compile(r"\[\^\d+\]")


@lru_cache(maxsize=None)
def _analyzer():
    import pymorphy3
    return pymorphy3.MorphAnalyzer()


@lru_cache(maxsize=None)
# Every lemma of every parse: matching on the intersection avoids false positives.
def _lemmas(word: str) -> frozenset[str]:
    return frozenset(p.normal_form.replace("ё", "е") for p in _analyzer().parse(word))


@dataclass(frozen=True)
class Token:
    word: str  # as written
    lemmas: frozenset[str]
    before: str  # the text in front of the word (footnote marks removed)


# The one normalisation for matching: footnote marks removed, lowercase, ё -> е.
def tokens(text: str) -> list[Token]:
    clean = _MARK.sub("", text)
    return [Token(m.group(), _lemmas(m.group().lower().replace("ё", "е")), clean[:m.start()])
            for m in _WORD.finditer(clean)]


# Every occurrence of the term in the text, as the tokens that make it up.
def term_occurrences(text: str, term_ru: str) -> list[list[Token]]:
    toks = tokens(text)
    return [toks[i:j] for i, j in _spans([t.lemmas for t in toks], _lemma_seq(term_ru))]


def _spans(text_words: list[frozenset[str]], term: list[frozenset[str]]) -> list[tuple[int, int]]:
    k = len(term)
    if not k:
        return []
    return [(i, i + k) for i in range(len(text_words) - k + 1)
            if all(text_words[i + j] & term[j] for j in range(k))]


def _contains(text_words: list[frozenset[str]], term: list[frozenset[str]]) -> bool:
    return bool(_spans(text_words, term))


def _lemma_seq(text: str) -> list[frozenset[str]]:
    return [t.lemmas for t in tokens(text)]


# entry id -> the first key of that entry found in text (the remark names what the original holds)
def _longest_match_entries(text: str, tb: Termbase) -> dict[int, str]:
    index = {}
    for e in tb.entries:
        if e.status == CURRENT:
            for k in (e.zh, *e.aliases):
                if len(k) > 1:
                    index.setdefault(k, e)
    by_first: dict[str, list[str]] = {}
    for k in sorted(index, key=len, reverse=True):
        by_first.setdefault(k[0], []).append(k)
    found: dict[int, str] = {}
    i = 0
    while i < len(text):
        k = next((k for k in by_first.get(text[i], ()) if text.startswith(k, i)), None)
        if k is None:
            i += 1
        else:
            found.setdefault(id(index[k]), k)
            i += len(k)
    return found


# A match inside a current term's span is not the old variant ("Дао" in "Великое Дао").
# The cover is computed only on a hit: scanning every current term per paragraph made `soft` take minutes.
# `covering` are the current entries that may cover a hit: those in the paragraph's оригинал in soft checks,
# every current entry for a footnote (it has no оригинал paragraph).
def _obsolete_in(seq: list[frozenset[str]], term: list[frozenset[str]], covering: list[Entry]) -> bool:
    hits = _spans(seq, term)
    if not hits:
        return False
    cover = [s for c in covering for s in _spans(seq, _lemma_seq(c.ru))]
    return any(not any(a <= s and t <= b for a, b in cover) for s, t in hits)


def obsolete_in(text: str, old_ru: str, tb: Termbase) -> bool:
    return _obsolete_in(_lemma_seq(text), _lemma_seq(old_ru), [c for c in tb.entries if c.status == CURRENT])


def soft(parsed: ParsedChapter, original: Chapter, tb: Termbase, terms: bool = True) -> list[Finding]:
    out: list[Finding] = []
    if len(parsed.notes) > MAX_FOOTNOTES:
        out.append(Finding("footnotes_many", parsed.id, f"{len(parsed.notes)} footnotes"))
    if not terms:
        return out
    paras = [(n, text, _lemma_seq(text)) for n, text in sorted(parsed.paragraphs)]
    whole = [w for _, _, seq in paras for w in seq]
    occurring = [_longest_match_entries(p, tb) for p in original.paragraphs]
    current = {e.zh: e.ru for e in tb.entries if e.status == CURRENT}
    all_current = [e for e in tb.entries if e.status == CURRENT]
    by_id = {id(e): e for e in all_current}
    # Coverage limits (inherited from _longest_match_entries): a one-char zh/alias is skipped, a key swallowed by a longer
    # match does not count, and a key shared by several entries is attributed only to the first.
    covers = [[by_id[i] for i in found if i in by_id] for found in occurring]

    def covering(n: int) -> list[Entry]:
        # A translation paragraph beyond the оригинал has nothing to check against: any current entry may cover.
        return covers[n - 1] if 0 < n <= len(covers) else all_current
    for e in tb.entries:
        term = _lemma_seq(e.ru)
        if e.status == OBSOLETE:
            for n, text, seq in paras:
                if _obsolete_in(seq, term, covering(n)):
                    if e.zh in current:
                        out.append(Finding("term_obsolete", parsed.id, f"[{n}] {e.ru} → {current[e.zh]}"))
                    else:  # no current variant (hand-edited termbase): a флаг for the human, no правка remark
                        out.append(Finding("term_obsolete", parsed.id, f"{e.ru} in paragraph {n}, no current variant of {e.zh}"))
                    break
        elif e.status == CURRENT:
            # Case-blind on purpose: casing is contextual (a lowercase use of a proper name is legitimate),
            # so the model chooses it and this check only looks for the lemma sequence.
            at = [i for i, found in enumerate(occurring, 1) if id(e) in found]
            if at and not _contains(whole, term):
                out += [Finding("term_missing", parsed.id, f"[{i}] {occurring[i - 1][id(e)]} — {e.ru}")
                        for i in at[:MAX_MISSING_PARAGRAPHS]]
    return out
