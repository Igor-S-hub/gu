from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import config, corpus, runner


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="gu_pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="translate from the first untranslated глава")
    r.add_argument("--config", default="pipeline.toml")
    r.add_argument("--original", default="original")
    r.add_argument("--root", default=".", help="repo root: translation/ and commits go here")
    r.add_argument("--limit-chapters", type=int, help="stop after at least N глав")
    r.add_argument("--from", dest="first", type=int, help="first global глава number to translate")
    r.add_argument("--to", dest="last", type=int, help="last global глава number to translate")
    r.add_argument("--dry-run", action="store_true", help="print the translator invocation and the argv of each later step (placeholder messages, since they depend on model answers; conditional steps are marked), do not call codex")
    pr = sub.add_parser("probe", help="translate one глава with an empty карточка into probe-output/, change nothing else")
    pr.add_argument("target", help="<volume>/<n>, e.g. 4/18")
    pr.add_argument("--config", default="pipeline.toml")
    pr.add_argument("--original", default="original")
    pr.add_argument("--root", default=".")
    pr.add_argument("--out", help="output directory (default: <root>/probe-output)")
    rc = sub.add_parser("rank-candidates", help="rank term candidates over the whole оригинал into a text file")
    rc.add_argument("--original", default="original")
    rc.add_argument("--out", default="termbase-candidates.txt")
    rc.add_argument("--top", type=int, default=400, help="how many non-蛊 candidates to list")
    rc.add_argument("--volume", type=int, action="append", help="restrict to a volume (repeatable)")
    sc = sub.add_parser("seed-check", help="check the затравка against the candidate list; fill first chapters")
    sc.add_argument("--original", default="original")
    sc.add_argument("--candidates", default="termbase-candidates.txt")
    sc.add_argument("--decisions", default="seed-decisions.txt")
    sc.add_argument("--termbase", default="termbase.txt")
    sc.add_argument("--next", type=int, default=0, help="print the next N undecided candidates")
    args = ap.parse_args(argv)
    if args.cmd == "seed-check":
        from . import seed
        return seed.main(args.candidates, args.decisions, args.termbase, corpus.load(args.original), args.next)
    if args.cmd == "rank-candidates":
        from . import candidates
        path, gu, total = candidates.run(corpus.load(args.original), args.out, top=args.top,
                                         volumes=set(args.volume) if args.volume else None)
        print(f"{path}: {gu} candidates ending in 蛊, {total} candidates in total")
        return 0
    try:
        cfg = config.load(args.config)
    except (config.ConfigError, ValueError) as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2
    chapters = corpus.load(args.original)
    if args.cmd == "probe":
        try:
            vol, n = (int(x) for x in args.target.split("/"))
            print(runner.probe(cfg, chapters, Path(args.root), vol, n, out_dir=args.out))
        except ValueError:
            print("probe target must look like 4/18", file=sys.stderr)
            return 2
        except runner.HardStop:
            return 1
        return 0
    try:
        runner.run(cfg, chapters, Path(args.root), limit_chapters=args.limit_chapters,
                   first=args.first, last=args.last,
                   dry_run=args.dry_run)
    except runner.HardStop:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
