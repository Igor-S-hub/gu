from __future__ import annotations

from bisect import bisect_right
from pathlib import Path

from .corpus import Chapter
from .termbase import CURRENT, Termbase, TermbaseError, fold_yo_text, parse_line, ru_key

ACCEPT, ALIAS, REJECT = "accept", "alias:", "reject:"


def read_candidates(path: Path | str) -> list[str]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [ln for ln in lines if "\t" in ln and not ln.startswith("#")]


def read_decisions(path: Path | str) -> tuple[dict[str, str], list[str]]:
    path = Path(path)
    out: dict[str, str] = {}
    errors: list[str] = []
    if not path.exists():
        return out, errors
    for n, ln in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        cand, _, decision = (x.strip() for x in ln.partition("|"))
        ok = decision == ACCEPT or (decision.startswith((ALIAS, REJECT)) and decision.split(":", 1)[1].strip())
        if not cand or not ok:
            errors.append(f"{path}:{n}: expected `candidate | accept`, `| alias: zh` or `| reject: reason`: {ln!r}")
        elif cand in out:
            errors.append(f"{path}:{n}: {cand} is decided twice")
        else:
            out[cand] = decision
    return out, errors


def _first_chapters(keys: set[str], chapters: list[Chapter]) -> dict[str, int]:
    texts = ["\n".join([c.title, *c.paragraphs]) for c in chapters]
    starts, pos = [], 0
    for t in texts:
        starts.append(pos)
        pos += len(t) + 1
    whole = "\n".join(texts)
    out = {}
    for k in keys:
        i = whole.find(k)
        if i >= 0:
            out[k] = chapters[bisect_right(starts, i) - 1].global_number
    return out


def _fill_first(path: Path, firsts: dict[str, int]) -> int:
    lines = path.read_text(encoding="utf-8").splitlines()
    filled = 0
    for i, ln in enumerate(lines):
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        e = parse_line(ln)
        found = [firsts[k] for k in (e.zh, *e.aliases) if k in firsts]
        if e.first is None and found:
            e.first = min(found)
            lines[i] = e.line()
            filled += 1
    if filled:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return filled


def check(candidates: Path | str, decisions: Path | str, termbase: Path | str,
          chapters: list[Chapter]) -> tuple[list[str], list[str], int]:
    cands = [ln.split("\t", 1)[0] for ln in read_candidates(candidates)]
    decided, errors = read_decisions(decisions)
    errors += [f"{c} is decided but is not a candidate" for c in decided if c not in set(cands)]
    if Path(termbase).exists():
        text = Path(termbase).read_text(encoding="utf-8")
        if (folded := fold_yo_text(text)) != text:
            Path(termbase).write_text(folded, encoding="utf-8")
    try:
        tb = Termbase.load(termbase)
    except TermbaseError as e:
        return errors + [str(e)], [], 0
    current = [e for e in tb.entries if e.status == CURRENT]
    by_zh = {e.zh: e for e in current}
    keys = tb.keys()
    for c, d in decided.items():
        if d == ACCEPT and c not in by_zh:
            errors.append(f"{c} | accept: no entry with zh {c}")
        elif d.startswith(ALIAS):
            zh = d.split(":", 1)[1].strip()
            if zh not in by_zh or c not in by_zh[zh].aliases:
                errors.append(f"{c} | {d}: {c} is not in the aliases of an entry with zh {zh}")
        elif d.startswith(REJECT) and c in keys:
            errors.append(f"{c} | reject: {c} is still a key of the termbase")
    ru: dict[str, str] = {}
    for e in current:
        other = ru.setdefault(ru_key(e.ru), e.zh)
        if other != e.zh:
            errors.append(f"ru «{e.ru}» is shared by {other} and {e.zh}: one referent → alias, two referents → two ru")
    firsts = _first_chapters(keys, chapters)
    errors += [f"key {k} does not occur in the оригинал" for k in sorted(keys - firsts.keys())]
    filled = _fill_first(Path(termbase), firsts) if Path(termbase).exists() else 0
    undecided = [ln for ln in read_candidates(candidates) if ln.split("\t", 1)[0] not in decided]
    return errors, undecided, filled


def main(candidates: str, decisions: str, termbase: str, chapters: list[Chapter], next_n: int) -> int:
    errors, undecided, filled = check(candidates, decisions, termbase, chapters)
    for e in errors:
        print("ERROR", e)
    total = len(read_candidates(candidates))
    print(f"decided {total - len(undecided)} of {total}; errors {len(errors)}; first chapter filled for {filled} entries")
    if next_n and undecided:
        print(f"next {min(next_n, len(undecided))} undecided candidates (term, count, entropy, samples):")
        print("\n".join(undecided[:next_n]))
    if not errors and not undecided:
        print("COMPLETE")
    return 1 if errors else 0

