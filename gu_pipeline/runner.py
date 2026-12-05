"""Run loop: переводчик -> hard checks -> mechanics -> soft checks/правка -> летописец -> write files -> commit.

The limit gate waits before each пачка; a usage-limit error redoes the пачка after the reset. Soft checks, one правка per глава, the летописец (карточка) and флаги run before the files are written. The арбитр and ретроправка (`arbiter.py`) run at period boundaries, after the пачка commit.
Git and the translation files are the only state: the next глава is the first without a file.
Nothing is written until the whole пачка passed the hard checks, so a stop leaves nothing behind.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import arbiter, batcher, card, checks, engine, ledger, mechanics, mirror, notes, prompt, termbase
from .config import Config
from .corpus import Chapter

from .common import HardStop, OUT_DIR, QUEUE_FILE, TERMBASE_FILE, flag, out_path  # noqa: F401


def pending(chapters: list[Chapter], root: Path) -> list[Chapter]:
    """Глав from the first one without a translation file."""
    for i, ch in enumerate(chapters):
        if not out_path(root, ch).exists():
            return chapters[i:]
    return []


def run(cfg: Config, chapters: list[Chapter], root: Path | str, call=engine.run,
        limit_chapters: int | None = None, dry_run: bool = False,
        usage_path: Path | str | None = None, first: int | None = None, last: int | None = None,
        sleep=time.sleep, clock=time.time, limits=None) -> int:
    """Translate пачка by пачка. Returns the number of глав translated. Raises HardStop.

    `first`/`last` restrict the work to global numbers in that range; `limit_chapters` stops
    after the пачка that reaches N глав. Every finished пачка is already committed.
    """
    limits = limits or engine.read_limits
    root = Path(root)
    usage_path = Path(usage_path) if usage_path else root / "usage.jsonl"
    step = cfg.steps["translator"]
    style = cfg.style.read_text(encoding="utf-8")
    if not dry_run:
        dirty = subprocess.run(["git", "status", "--porcelain", "--", OUT_DIR], cwd=root,
                               capture_output=True, text=True).stdout.strip()
        if dirty:
            raise HardStop(f"uncommitted files under {OUT_DIR}, clean them first:\n{dirty[:500]}")
    done = 0
    step_call = lambda inv, extra: _call_step(call, inv, usage_path, extra, cfg, limits, sleep, clock)
    if not dry_run:  # a missed арбитр run is caught up first
        left = pending(chapters, root)
        _periodic(cfg, chapters, root, left[0].global_number - 1 if left else chapters[-1].global_number if chapters else 0,
                  step_call, style)
    todo = [c for c in pending(chapters, root)
            if (first is None or c.global_number >= first) and (last is None or c.global_number <= last)]
    for batch in batcher.batches(todo, cfg.batch_hanzi):
        if limit_chapters is not None and done >= limit_chapters:
            break
        ledger.batch_line(batch)
        tb = _load_termbase(root)  # re-read every пачка: hand edits are picked up
        cd = _load_card(cfg, root)
        inv = engine.build_invocation("translator", step.role_file, step.model, step.effort,
                                      prompt.translator(style, batch, _previous(chapters, batch[0], root), tb, cd),
                                      cwd=root)
        if dry_run:
            engine.run(inv, usage_path, dry_run=True)
            done += len(batch)
            continue
        res = _call_step(call, inv, usage_path, {"batch": [c.global_number for c in batch]}, cfg, limits, sleep, clock)
        ledger.step_line("translator", res)
        try:
            _accept(batch, res, root, tb, soft=lambda parsed: _soft_pass(cfg, batch, parsed, tb, root, style, step_call),
                    chronicle=(lambda parsed: _chronicle(cfg, batch, parsed, cd, root, step_call)) if cd else None)
        except HardStop as e:
            ledger.stop_line(e.reason, e.session_id)
            ledger.record_flags(root / "flags.jsonl", batch, e.flags, e.session_id)
            raise
        done += len(batch)
        _periodic(cfg, chapters, root, batch[-1].global_number, step_call, style)
    return done


PROBE_DIR = "probe-output"


def probe(cfg: Config, chapters: list[Chapter], root: Path | str, volume: int, number: int, call=engine.run,
          usage_path: Path | str | None = None, out_dir: Path | str | None = None,
          sleep=time.sleep, clock=time.time, limits=None) -> Path:
    """One глава, empty карточка, current термбаза: translator, hard checks, soft checks, правка.

    The same steps as `run` up to the правка; no летописец, merge, queue or commit. The result and the флаги
    go to `probe-output/` (untracked); calls are logged in usage.jsonl with `"probe": true`. Returns the md path.
    """
    limits = limits or engine.read_limits
    root = Path(root)
    usage_path = Path(usage_path) if usage_path else root / "usage.jsonl"
    ch = next((c for c in chapters if c.volume == volume and c.number == number), None)
    if ch is None:
        raise HardStop(f"probe: no glava {volume}/{number}")
    step, style = cfg.steps["translator"], cfg.style.read_text(encoding="utf-8")
    step_call = lambda inv, extra: _call_step(call, inv, usage_path, {**extra, "probe": True}, cfg, limits, sleep, clock)
    batch, tb = [ch], _load_termbase(root)
    ledger.batch_line(batch)
    inv = engine.build_invocation("translator", step.role_file, step.model, step.effort,
                                  prompt.translator(style, batch, _previous(chapters, ch, root), tb, card.Card()),
                                  cwd=root)
    res = step_call(inv, {"batch": [ch.global_number]})
    ledger.step_line("translator", res)
    target = Path(out_dir) if out_dir else root / PROBE_DIR
    target = target / f"volume {volume}"
    try:
        parsed, flags = _validate(batch, res, soft=lambda parsed: _soft_pass(cfg, batch, parsed, tb, root, style, step_call))
    except HardStop as e:
        ledger.stop_line(e.reason, e.session_id)
        raise
    target.mkdir(parents=True, exist_ok=True)
    path = target / f"{number}.md"
    path.write_text(mechanics.render_md(ch.number, parsed[0]), encoding="utf-8")
    (target / f"{number}.flags.jsonl").unlink(missing_ok=True)
    if flags:
        ledger.record_flags(target / f"{number}.flags.jsonl", batch, flags, res.session_id)
        for fl in flags:
            ledger.flag_line(fl)
    ledger.chapter_line(ch, parsed[0].title)
    return path


def _periodic(cfg: Config, chapters: list[Chapter], root: Path, done_upto: int, step_call, style: str) -> None:
    """For every passed boundary without its report: the арбитр (and its ретроправки), then the рецензент примечаний."""
    todo: dict[int, list] = {b: [] for b in range(cfg.arbiter_period, done_upto + 1, cfg.arbiter_period)}
    for b in (arbiter.missing_boundaries(root, cfg.arbiter_period, done_upto) if cfg.arbiter_enabled else []):
        todo[b].append(lambda b=b: arbiter.run_boundary(cfg, chapters, root, b, step_call, style))
    for b in (notes.missing_boundaries(root, cfg.arbiter_period, done_upto) if cfg.notes_enabled else []):
        todo[b].append(lambda b=b: notes.run_boundary(cfg, chapters, root, b, done_upto, step_call, style))
    for boundary in sorted(todo):
        for step in todo[boundary]:
            try:
                step()
            except HardStop as e:
                ledger.stop_line(e.reason, e.session_id)
                ledger.record_flags(root / "flags.jsonl", [],
                                    [{**f, "chapter": f["chapter"] or boundary} for f in e.flags], e.session_id)
                raise


def _call_step(call, inv, usage_path, extra, cfg, limits, sleep, clock) -> engine.Result:
    """One step call behind the limit gate; a usage-limit answer is discarded and the call redone after the reset."""
    while True:
        lim = _gate(cfg.limit_threshold, limits, sleep, clock)
        res = _call_with_retry(call, inv, usage_path, {**extra, **_used_percent(lim)}, sleep)
        if not (res.failure and res.failure.kind == "usage_limit"):
            return res
        print(f"    usage limit hit mid-{inv.step}, discarded: {res.failure.message[:200]}", flush=True)
        _wait_after_limit_error(cfg.limit_threshold, limits, sleep, clock)


RESET_MARGIN = 120.0  # seconds to wait after resetsAt


def _used_percent(lim: engine.Limits) -> dict:
    return {"usedPercent": {"5h": lim.primary.used_percent, "week": lim.secondary.used_percent}}


def _wait_until(name: str, win: engine.Window, sleep, clock) -> None:
    until = win.resets_at + RESET_MARGIN
    ledger.limit_wait_line(name, win.used_percent, win.resets_at, until)
    sleep(max(RESET_MARGIN, until - clock()))  # a stale resetsAt must not cause a tight re-read loop


def _read(limits) -> engine.Limits:
    try:
        return limits()
    except engine.LimitReadError as e:
        raise HardStop(f"limit read: {e}") from e


def _gate(threshold: float, limits, sleep, clock) -> engine.Limits:
    """Before a пачка: while either window is at/above the threshold, wait for its reset + 2 min."""
    while True:
        lim = _read(limits)
        over = [(n, w) for n, w in lim.windows() if w.used_percent >= threshold]
        if not over:
            return lim
        _wait_until(*max(over, key=lambda nw: nw[1].resets_at), sleep, clock)


def _wait_after_limit_error(threshold: float, limits, sleep, clock) -> None:
    """After a usage-limit error wait for the exhausted window (fallback: the highest usedPercent)."""
    lim = _read(limits)
    over = [(n, w) for n, w in lim.windows() if w.used_percent >= threshold] or [max(lim.windows(), key=lambda nw: nw[1].used_percent)]
    _wait_until(*max(over, key=lambda nw: nw[1].resets_at), sleep, clock)


BACKOFF_FIRST, BACKOFF_MAX, PROGRESS_EVERY = 5.0, 60.0, 300.0


def _call_with_retry(call, inv, usage_path, extra, sleep) -> engine.Result:
    """Retry network/5xx failures without a cap; the Engine itself never retries.

    Waits grow from BACKOFF_FIRST to BACKOFF_MAX seconds. Every 5 minutes of accumulated waiting
    prints `HH:MM total_wait_time`. `sleep` is injectable for tests.
    """
    waited, printed, delay = 0.0, 0, BACKOFF_FIRST
    while True:
        res = call(inv, usage_path, extra=extra)
        if not (res.failure and res.failure.kind == "network"):
            return res
        sleep(delay)
        waited += delay
        delay = min(delay * 2, BACKOFF_MAX)
        while waited // PROGRESS_EVERY > printed:
            printed += 1
            ledger.wait_line(printed * PROGRESS_EVERY)


def _load_termbase(root: Path) -> termbase.Termbase:
    try:
        return termbase.Termbase.load(root / TERMBASE_FILE)
    except termbase.TermbaseError as e:
        raise HardStop(f"termbase: {e}") from e


def _load_card(cfg: Config, root: Path) -> card.Card | None:
    """The карточка, re-read every пачка; None when the летописец step is not configured."""
    if not cfg.card_enabled:
        return None
    try:
        return card.Card.load(root)
    except card.CardError as e:
        raise HardStop(f"card: {e}") from e


def _chronicle(cfg: Config, batch: list[Chapter], parsed: list[mirror.ParsedChapter], cd: card.Card, root: Path,
               step_call) -> tuple[card.Card, list[dict]]:
    """The летописец once per пачка (an empty or unparseable answer is retried once, then HardStop), then the
    plot limit: one "shorten" call, then a флаг if the plot is still too long. Returns the new card and флаги."""
    rows = cd.find(prompt.original_text(batch))
    step, extra = cfg.steps["chronicler"], {"batch": [c.global_number for c in batch]}
    inv = engine.build_invocation("chronicler", step.role_file, step.model, step.effort,
                                  prompt.chronicler(cd, rows, batch, parsed), cwd=root)
    new, err = None, ""
    for _ in range(2):
        res = step_call(inv, extra)
        ledger.step_line("chronicler", res)
        if res.failure:
            raise HardStop(f"chronicler engine {res.failure.kind}: {res.failure.message[:300]}", res.session_id)
        try:
            new = cd.apply(*card.parse_answer(res.text))
            break
        except card.CardError as e:
            err = str(e)
    if new is None:
        raise HardStop(f"chronicler: empty or unparseable answer twice ({err})", res.session_id)
    flags: list[dict] = []
    limit = cfg.plot_limit_tokens
    if card.estimate_tokens(new.plot) > limit:
        step = cfg.steps["plot_shrink"]
        inv = engine.build_invocation("plot_shrink", step.role_file, step.model, step.effort,
                                      prompt.plot_shrink(new.plot, limit), cwd=root)
        res = step_call(inv, extra)
        ledger.step_line("plot_shrink", res)
        if res.failure:
            raise HardStop(f"plot_shrink engine {res.failure.kind}: {res.failure.message[:300]}", res.session_id)
        if res.text and res.text.strip():
            new = card.Card(new.items, res.text.strip())
        if card.estimate_tokens(new.plot) > limit:
            flags.append(flag("plot_too_long", batch[0].global_number, None,
                              f"plot is ~{card.estimate_tokens(new.plot)} tokens, limit {limit}"))
    return new, flags


def _term_updates(batch: list[Chapter], parsed: list[mirror.ParsedChapter], tb: termbase.Termbase,
                  root: Path) -> list[str]:
    """Filter, merge and queue the terms of an accepted пачка; append to the files. Returns changed paths."""
    by_id = {p.id: p for p in parsed}
    new_lines, queue = [], []
    for ch in batch:
        p = by_id[ch.global_number]
        original = ch.title + "\n" + "\n".join(ch.paragraphs)
        added, collisions = termbase.merge(tb, termbase.filter_new_terms(p.new_terms, original, ch.global_number))
        new_lines += [e.line() for e in added]
        queue += [termbase.queue_line(ch.global_number, "collision", t) for _, t in collisions]
        queue += [termbase.queue_line(ch.global_number, "objection", o) for o in p.term_objections]
    termbase.append_lines(root / TERMBASE_FILE, new_lines)
    termbase.append_lines(root / QUEUE_FILE, queue)
    return [f for f, ls in ((TERMBASE_FILE, new_lines), (QUEUE_FILE, queue)) if ls]


def _previous(chapters: list[Chapter], first: Chapter, root: Path) -> tuple[Chapter, str] | None:
    """The глава before `first` and its committed translation; None for the novel's first глава."""
    prev = next((c for c in chapters if c.global_number == first.global_number - 1), None)
    if prev is None:
        return None
    path = out_path(root, prev)
    if not path.exists():
        print(f"WARNING: no committed translation of the previous glava (#{prev.global_number}); "
              "translating without a tail")
        return None
    return prev, path.read_text(encoding="utf-8")


def _finding_flag(f: checks.Finding) -> dict:
    m = re.match(r"\[(-?\d+)\]\s*(.*)", f.detail, re.S)
    return flag(f.check, f.chapter, int(m.group(1)) if m else None, m.group(2) if m else f.detail)


def _finding_remark(f: checks.Finding) -> tuple[int, str] | None:
    m = re.match(r"\[(\d+)\]\s*(.*)", f.detail, re.S)
    return (int(m.group(1)), f"{f.check}: {m.group(2)}") if m else None


def _apply_pravka(res: engine.Result, parsed: mirror.ParsedChapter, asked: set[int]) -> bool:
    """Substitute the corrected paragraphs. Any failure, unasked paragraph or CJK ignores the whole answer."""
    if res.failure or not res.text:
        return False
    try:
        fixed = mirror.parse_paragraphs(res.text)
    except mirror.ParseError:
        return False
    if not set(fixed) <= asked or any(checks.CJK.search(t) for t in fixed.values()):
        return False
    parsed.paragraphs = [(n, fixed.get(n, t)) for n, t in parsed.paragraphs]
    return True


def _soft_pass(cfg: Config, batch: list[Chapter], parsed: list[mirror.ParsedChapter], tb: termbase.Termbase,
               root: Path, style: str, step_call) -> list[dict]:
    """Soft checks, one правка per глава with term violations, re-check. Returns the remaining флаги."""
    by_id = {c.global_number: c for c in batch}
    flags: list[dict] = []
    for p in parsed:
        ch = by_id[p.id]
        found = checks.soft(p, ch, tb, terms=cfg.term_check)
        remarks = [r for r in map(_finding_remark, found) if r]
        if remarks:
            step = cfg.steps["pravka"]
            inv = engine.build_invocation("pravka", step.role_file, step.model, step.effort,
                                          prompt.pravka(style, tb, ch, p, remarks), cwd=root)
            res = step_call(inv, {"chapter": ch.global_number})
            ledger.step_line("pravka", res)
            if _apply_pravka(res, p, {n for n, _ in remarks}):
                found = checks.soft(p, ch, tb, terms=cfg.term_check)
        flags += [_finding_flag(f) for f in found]
    return flags


def _validate(batch: list[Chapter], res: engine.Result, soft=None) -> tuple[list[mirror.ParsedChapter], list[dict]]:
    """Parse the answer, hard checks, then soft checks and правка. Returns the parsed глав and the soft флаги."""
    sid = res.session_id
    if res.failure:
        raise HardStop(f"engine {res.failure.kind}: {res.failure.message[:300]}", sid,
                       [flag(f"engine_{res.failure.kind}", None, None, res.failure.message)])
    try:
        parsed = mirror.parse(res.text)
    except mirror.ParseError as e:
        raise HardStop(f"parse: {e}", sid, [flag("parse", None, None, str(e))]) from e
    found = checks.hard(parsed, batch)
    if found:
        raise HardStop("hard checks: " + "; ".join(
            f"{f.check} глава {f.chapter} {f.detail}".strip() for f in found[:10]), sid,
            [_finding_flag(f) for f in found])
    return parsed, (soft(parsed) if soft else [])


def _accept(batch: list[Chapter], res: engine.Result, root: Path, tb: termbase.Termbase | None = None,
            soft=None, chronicle=None) -> None:
    sid = res.session_id
    parsed, soft_flags = _validate(batch, res, soft)
    new_card = None
    if chronicle:
        try:
            new_card, card_flags = chronicle(parsed)
        except HardStop as e:  # keep the soft флаги already collected for this пачка
            e.flags = soft_flags + e.flags
            raise
        soft_flags += card_flags
    by_id = {p.id: p for p in parsed}
    a, b = batch[0], batch[-1]
    msg = f"translate: volume {a.volume}, glavy {a.number}-{b.number} (#{a.global_number}-{b.global_number})"
    tmp = Path(tempfile.mkdtemp(prefix=".pipeline-tmp-", dir=root))
    placed: list[Path] = []
    saved = {f: (root / f).read_bytes() if (root / f).exists() else None for f in (TERMBASE_FILE, QUEUE_FILE, card.PLOT_FILE, card.CHARACTERS_FILE)}
    try:
        drafts = []
        for ch in batch:
            draft = tmp / f"{ch.global_number}.md"
            draft.write_text(mechanics.render_md(ch.number, by_id[ch.global_number]), encoding="utf-8")
            drafts.append((draft, out_path(root, ch)))
        for draft, path in drafts:  # move into place right before the commit
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(draft, path)
            placed.append(path)
        files = [str(p.relative_to(root)) for p in placed]
        files += _term_updates(batch, parsed, tb or termbase.Termbase(), root)
        if new_card:
            (root / card.PLOT_FILE).write_text(new_card.plot_text(), encoding="utf-8")
            (root / card.CHARACTERS_FILE).write_text(new_card.characters_text(), encoding="utf-8")
            files += [card.PLOT_FILE, card.CHARACTERS_FILE]
        subprocess.run(["git", "add", "--", *files], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", msg, "--", *files], cwd=root, check=True,
                       capture_output=True)
    except (subprocess.CalledProcessError, OSError) as e:
        if placed:
            subprocess.run(["git", "reset", "-q", "--", *[str(p.relative_to(root)) for p in placed]],
                           cwd=root, capture_output=True)
            for p in placed:
                p.unlink(missing_ok=True)
        for f, old in saved.items():  # undo the appended term lines
            if old is None:
                (root / f).unlink(missing_ok=True)
            else:
                (root / f).write_bytes(old)
            subprocess.run(["git", "reset", "-q", "--", f], cwd=root, capture_output=True)
        detail = e.stderr.decode(errors="replace") if isinstance(e, subprocess.CalledProcessError) else str(e)
        raise HardStop(f"commit: {detail[:300]}", sid) from e
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for ch in batch:
        ledger.chapter_line(ch, by_id[ch.global_number].title)
    if soft_flags:  # soft флаги never go into the md
        ledger.record_flags(root / "flags.jsonl", batch, soft_flags, sid)
        for fl in soft_flags:
            ledger.flag_line(fl)
