"""Command line: `python -m gu_pipeline run [--config pipeline.toml] [--limit-chapters N] [--dry-run]`."""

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
    r.add_argument("--dry-run", action="store_true", help="print invocations, do not call codex")
    args = ap.parse_args(argv)
    try:
        cfg = config.load(args.config)
    except (config.ConfigError, ValueError) as e:
        print(f"config error: {e}", file=sys.stderr)
        return 2
    chapters = corpus.load(args.original)
    try:
        runner.run(cfg, chapters, Path(args.root), limit_chapters=args.limit_chapters,
                   first=args.first, last=args.last,
                   dry_run=args.dry_run)
    except runner.HardStop:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
