from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import common, config, corpus, runner, termbase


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
    co = sub.add_parser("core", help="print the ядро of a volume in Russian for the human's veto")
    co.add_argument("volume", type=int)
    co.add_argument("--config", default="pipeline.toml")
    co.add_argument("--original", default="original")
    co.add_argument("--root", default=".")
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
    cw = sub.add_parser("common-words", help="list current entries that look like common words (backfill for the арбитр)")
    cw.add_argument("--config", default="pipeline.toml")
    cw.add_argument("--original", default="original")
    cw.add_argument("--root", default=".")
    cw.add_argument("--threshold", type=int, help="override common_word_chapters")
    cw.add_argument("--enqueue", action="store_true", help="append them to the арбитр queue as common_word items")
    pp = sub.add_parser("pilot-pack", help="pack two pilot variants for blind оценщики, with expense and plot growth")
    pp.add_argument("variants", nargs=2, help="worktree roots of the two variants, labelled A and B in this order")
    pp.add_argument("--chapters", required=True, help="global глава numbers, e.g. 1-20")
    pp.add_argument("--original", default="original")
    pp.add_argument("--out", default="pilot-eval")
    pm = sub.add_parser("pilot-merge", help="check the оценщик reports and write merged.md")
    pm.add_argument("--out", default="pilot-eval")
    args = ap.parse_args(argv)
    if args.cmd in ("pilot-pack", "pilot-merge"):
        from . import pilot
        out = Path(args.out)
        if args.cmd == "pilot-pack":
            errors = pilot.pack(corpus.load(args.original), [Path(v) for v in args.variants],
                                pilot.parse_range(args.chapters), out)
            print("\n".join(errors) or f"packed: {out}/A, {out}/B, {out}/{pilot.EXPENSE_FILE}")
            return 1 if errors else 0
        text, errors = pilot.merge(out)
        if errors:
            print("\n".join(errors))
            return 1
        (out / pilot.MERGED_FILE).write_text(text, encoding="utf-8")
        print(f"COMPLETE: {out / pilot.MERGED_FILE}")
        return 0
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
    if args.cmd == "common-words":
        return _common_words(args.threshold or cfg.common_word_chapters, chapters, Path(args.root), args.enqueue)
    if args.cmd == "core":
        return _core(cfg, chapters, Path(args.root), args.volume)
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
    except runner.HardStop as e:
        if not e.logged:  # raised outside a step, e.g. a bad карточка or термбаза file
            runner._log_stop(e)
        return 1
    return 0


def _common_words(threshold: int, chapters: list[corpus.Chapter], root: Path, enqueue: bool) -> int:
    try:
        tb = termbase.Termbase.load(root / common.TERMBASE_FILE)
        queue = termbase.read_queue(root / common.QUEUE_FILE)
    except termbase.TermbaseError as e:
        print(f"termbase: {e}", file=sys.stderr)
        return 2
    found = termbase.common_words(tb, chapters, threshold)
    for e, k in found:
        print(f"{e.zh} | {e.ru} | {k} | {e.first}")
    if enqueue:
        queued = {text.split(" — ")[0] for _, kind, text in queue if kind == "common_word"}
        lines = [termbase.queue_line(e.first, "common_word", termbase.common_word_text(e.zh, e.ru, k))
                 for e, k in found if e.zh not in queued]
        path = root / common.QUEUE_FILE
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        if lines:
            path.write_text((old if not old or old.endswith("\n") else old + "\n") + "\n".join(lines) + "\n",
                            encoding="utf-8")
        print(f"queued {len(lines)} of {len(found)}", file=sys.stderr)
    return 0


# A veto before the volume starts is a hand edit of the термбаза; after глав are translated it is a variant
# change through the арбитр path.
def _core(cfg: config.Config, chapters: list[corpus.Chapter], root: Path, volume: int) -> int:
    vol = [c for c in chapters if c.volume == volume]
    if not vol:
        print(f"нет тома {volume}", file=sys.stderr)
        return 2
    try:
        tb = termbase.Termbase.load(root / common.TERMBASE_FILE)
        stored = termbase.read_core(root / termbase.CORE_FILE).get(volume)
    except termbase.TermbaseError as e:
        print(f"termbase: {e}", file=sys.stderr)
        return 2
    ranked = termbase.rank_core(tb, vol, len(tb.entries))
    counts = {id(e): n for e, n, _ in ranked}
    if stored is None:
        core = [e for e, _, _ in ranked[:cfg.core_size]]
        print(f"Ядро тома {volume} ({len(core)} из core_size = {cfg.core_size}), будет закреплено первой пачкой тома.")
    else:
        core = termbase.resolve_core(tb, stored)
        print(f"Ядро тома {volume} ({len(core)}), закреплено в {termbase.CORE_FILE}; "
              "менять вариант теперь только через арбитра.")
    print("zh — ru — тип — примечание — в скольких главах тома")
    for e in core:
        print(f"{e.zh} — {e.ru} — {e.type} — {e.note} — {counts.get(id(e), 0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
