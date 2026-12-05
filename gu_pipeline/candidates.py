"""Seed ranking: rank term candidates over the whole оригинал (port of research/term_candidates.py).

Pipeline: n-gram counts over Han runs -> min frequency -> edge stop-chars -> accessor variety and
branching entropy on both sides -> inner stop-chars -> jieba dictionary vs general vocabulary ->
nested-term suppression (C-value style: a candidate mostly covered by longer candidates is dropped)
-> ranking. The output is a plain text file for the agent composing the затравка.
Needs the optional dependency `jieba` (pip install .[seed]) only for the general-vocabulary contrast.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from .corpus import Chapter

HAN = re.compile(r"[一-鿿]+")
BAD_START = set("有用到中然上下的了是在这那此其一个只些把被和与及也都就又还而但却已不没很更最所之以于从向对给让将着过地得么呢吗吧啊呀他她它我你们")
INNER_BAD = set("的了只个这那是在把被")
BAD_END = set("的了是在这那此其一个只些把被和与及也都就又还而但却已不没很更最所之以于从向对给让将着过地得么呢吗吧啊呀他她它我你们说道")
SUFFIX = "蛊"


@dataclass
class Candidate:
    text: str
    count: int
    left_entropy: float
    right_entropy: float
    samples: list[str]


def _entropy(c: Counter) -> float:
    n = sum(c.values())
    return -sum(v / n * math.log2(v / n) for v in c.values()) if n else 0.0


def _runs(chapters: list[Chapter]) -> list[str]:
    return [r for ch in chapters for r in HAN.findall("\n".join([ch.title, *ch.paragraphs]))]


def _count(runs: list[str], maxlen: int, floor: int) -> Counter:
    """n-gram counts; a longer gram is counted only if its prefix is frequent (apriori pruning)."""
    cnt: Counter = Counter()
    for r in runs:
        for i in range(len(r) - 1):
            cnt[r[i:i + 2]] += 1
    levels = {2: {s: c for s, c in cnt.items() if c >= floor}}
    cnt = Counter(levels[2])
    for n in range(3, maxlen + 1):
        prev = levels[n - 1]
        cur: Counter = Counter()
        for r in runs:
            for i in range(len(r) - n + 1):
                if r[i:i + n - 1] in prev:
                    cur[r[i:i + n]] += 1
        levels[n] = {s: c for s, c in cur.items() if c >= floor}
        cnt.update(levels[n])
    return cnt


def _general_freq() -> dict[str, int]:
    import jieba
    path = Path(jieba.__file__).parent / "dict.txt"
    gen: dict[str, int] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].isdigit():
            gen[parts[0]] = int(parts[1])
    return gen


def rank(chapters: list[Chapter], *, min_freq: int = 5, suffix_min_freq: int = 3, maxlen: int = 6,
         min_av: int = 3, min_ent: float = 1.0, gen_max: int = 50, general: dict[str, int] | None = None,
         samples: int = 3) -> tuple[list[Candidate], Counter]:
    """Return surviving candidates (best first) and per-stage survivor counts."""
    runs = _runs(chapters)
    cnt = _count(runs, maxlen, min(min_freq, suffix_min_freq))
    stage: Counter = Counter()
    wanted = {s for s, c in cnt.items() if c >= (suffix_min_freq if s.endswith(SUFFIX) else min_freq)}
    stage["freq"] = len(wanted)
    wanted = {s for s in wanted if s[0] not in BAD_START and (s.endswith(SUFFIX) or s[-1] not in BAD_END)}
    stage["edges"] = len(wanted)
    left: dict[str, Counter] = defaultdict(Counter)
    right: dict[str, Counter] = defaultdict(Counter)
    for r in runs:
        L = len(r)
        for n in range(2, maxlen + 1):
            for i in range(L - n + 1):
                s = r[i:i + n]
                if s in wanted:
                    left[s][r[i - 1] if i > 0 else "^"] += 1
                    right[s][r[i + n] if i + n < L else "$"] += 1
    stats: dict[str, tuple[int, float, float]] = {}
    for s in wanted:
        le, re_ = _entropy(left[s]), _entropy(right[s])
        if min(len(left[s]), len(right[s])) < min_av or min(le, re_) < min_ent:
            continue
        if any(ch in INNER_BAD for ch in s[1:-1]):
            continue
        stats[s] = (cnt[s], le, re_)
    stage["av+inner"] = len(stats)
    if general is not None:
        stats = {s: v for s, v in stats.items() if general.get(s, 0) < gen_max}
    stage["general"] = len(stats)
    sup: Counter = Counter()  # occurrences of s inside longer surviving candidates, as prefix or suffix
    for t, v in stats.items():
        for k in range(2, len(t)):
            sup[t[:k]] += v[0]
            sup[t[-k:]] += v[0]
    keep = {s: v for s, v in stats.items() if sup[s] < 0.7 * v[0]}
    stage["nested"] = len(keep)
    ranked = sorted(keep.items(), key=lambda kv: -kv[1][0] * min(kv[1][1], kv[1][2]))
    found: dict[str, list[str]] = {s: [] for s, _ in ranked}
    for ch in chapters:
        text = "\n".join([ch.title, *ch.paragraphs])
        for s, hits in found.items():
            if len(hits) < samples and s in text:
                hits.append(f"{ch.volume}/{ch.number}")
    return [Candidate(s, v[0], v[1], v[2], found[s]) for s, v in ranked], stage


def render(cands: list[Candidate], stage: Counter, *, top: int = 400) -> str:
    gu = [c for c in cands if c.text.endswith(SUFFIX)]
    other = [c for c in cands if not c.text.endswith(SUFFIX)][:top]

    def lines(cs: list[Candidate]) -> list[str]:
        return [f"{c.text}\t{c.count}\t{c.left_entropy:.2f}/{c.right_entropy:.2f}\t{' '.join(c.samples)}" for c in cs]

    out = ["# Term candidates (generated by `rank-candidates`)",
           "# columns: term, count, left/right entropy, sample locations (volume/chapter)",
           f"# stages: {dict(stage)}", "", f"## Section 1: candidates ending in {SUFFIX} ({len(gu)})", *lines(gu),
           "", f"## Section 2: top {len(other)} other candidates", *lines(other), ""]
    return "\n".join(out)


def run(chapters: list[Chapter], out: Path | str, *, top: int = 400, volumes: set[int] | None = None) -> tuple[Path, int, int]:
    chs = [c for c in chapters if volumes is None or c.volume in volumes]
    try:
        general = _general_freq()
    except ImportError:
        raise SystemExit("rank-candidates needs jieba: pip install '.[seed]'")
    cands, stage = rank(chs, general=general)
    out = Path(out)
    out.write_text(render(cands, stage, top=top), encoding="utf-8")
    return out, sum(c.text.endswith(SUFFIX) for c in cands), len(cands)
