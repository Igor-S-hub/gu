"""Cheap candidate-term extraction for Chinese fiction (no deps).

n-gram counts over Han runs -> min frequency -> boundary filters
(stop-chars at edges) -> accessor variety / branching entropy on both
sides -> nested-substring suppression -> ranked list.
Usage: python3 term_candidates.py DIR [--suffix 蛊] [--top N]
"""
import argparse, math, re, sys
from collections import Counter, defaultdict
from pathlib import Path

HAN = re.compile(r"[一-鿿]+")
# characters that rarely start / end a proper term in this genre
BAD_START = set("有用到中然上下的了是在这那此其一个只些把被和与及也都就又还而但却已不没很更最所之以于从向对给让将着过地得么呢吗吧啊呀他她它我你们")
INNER_BAD = set("的了只个这那是在把被")
BAD_END = set("的了是在这那此其一个只些把被和与及也都就又还而但却已不没很更最所之以于从向对给让将着过地得么呢吗吧啊呀他她它我你们说道")

def load(d):
    runs = []
    for p in sorted(Path(d).glob("*.md")):
        runs += HAN.findall(p.read_text(encoding="utf-8"))
    return runs

def entropy(c):
    n = sum(c.values()); return -sum(v/n*math.log2(v/n) for v in c.values()) if n else 0.0

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("dir"); ap.add_argument("--suffix", default="")
    ap.add_argument("--min-freq", type=int, default=5); ap.add_argument("--maxlen", type=int, default=6)
    ap.add_argument("--min-av", type=int, default=3); ap.add_argument("--min-ent", type=float, default=1.0)
    ap.add_argument("--top", type=int, default=60)
    ap.add_argument("--general", help="jieba dict.txt for general-vocabulary contrast")
    ap.add_argument("--gen-max", type=int, default=50, help="drop if general-dict freq >= this"); a = ap.parse_args()
    runs = load(a.dir)
    cnt, left, right = Counter(), defaultdict(Counter), defaultdict(Counter)
    for r in runs:
        L = len(r)
        for n in range(2, a.maxlen + 1):
            for i in range(L - n + 1):
                s = r[i:i+n]; cnt[s] += 1
                left[s][r[i-1] if i > 0 else "^"] += 1
                right[s][r[i+n] if i+n < L else "$"] += 1
    stats = {}
    stage = Counter()
    for s, c in cnt.items():
        if a.suffix and not s.endswith(a.suffix): continue
        stage["raw"] += 1
        if c < a.min_freq: continue
        stage["freq"] += 1
        if s[0] in BAD_START or (s[-1] in BAD_END and not a.suffix): continue
        stage["edges"] += 1
        lav, rav = len(left[s]), len(right[s])
        le, re_ = entropy(left[s]), entropy(right[s])
        if min(lav, rav) < a.min_av or min(le, re_) < a.min_ent: continue
        stage["av/entropy"] += 1
        stats[s] = (c, le, re_)
    # drop strings with a function char inside (这只仙蛊, 转的蛊)
    stats = {s: v for s, v in stats.items() if not any(ch in INNER_BAD for ch in s[1:-1])}
    # general-vocabulary contrast: drop words common in a general dictionary (jieba dict.txt)
    if a.general:
        gen = {}
        for line in open(a.general, encoding="utf-8"):
            w, f, *_ = line.split(); gen[w] = int(f)
        stats = {s: v for s, v in stats.items() if gen.get(s, 0) < a.gen_max}
    stage["inner+general"] = len(stats)
    # nested-substring suppression: drop s if longer surviving candidates that contain it
    # (as a left or right extension) cover >=70% of its occurrences
    keep = {}
    for s, v in stats.items():
        c = v[0]
        sup = sum(stats[t][0] for t in stats if len(t) > len(s) and (t.endswith(s) or t.startswith(s)))
        if sup < 0.7*c: keep[s] = v
    stage["nested"] = len(keep)
    print("stages:", dict(stage), file=sys.stderr)
    ranked = sorted(keep.items(), key=lambda kv: -kv[1][0] * min(kv[1][1], kv[1][2]))
    for s, (c, le, re_) in ranked[:a.top]:
        print(f"{s}\t{c}\t{le:.2f}\t{re_:.2f}")
    print(f"TOTAL\t{len(keep)}", file=sys.stderr)

if __name__ == "__main__":
    main()
