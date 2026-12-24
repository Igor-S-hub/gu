from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

from . import arbiter, batcher, card, checks, engine, ledger, mechanics, mirror, notes, prompt, termbase
from . import config
from .config import Config
from .corpus import Chapter

from .common import HardStop, OUT_DIR, QUEUE_FILE, TERMBASE_FILE, flag, out_path  # noqa: F401


def pending(chapters: list[Chapter], root: Path) -> list[Chapter]:
    for i, ch in enumerate(chapters):
        if not out_path(root, ch).exists():
            return chapters[i:]
    return []


class LimitRestart(Exception):
    pass


def _redo_on_limit(work):
    while True:
        try:
            return work()
        except LimitRestart:
            print("    redoing the unit from a fresh session", flush=True)


def _context(cfg: Config, root, usage_path, limits):
    root = Path(root)
    return (root, Path(usage_path) if usage_path else root / "usage.jsonl", cfg.steps["translator"],
            cfg.style.read_text(encoding="utf-8"), limits or engine.read_limits)


def _log_stop(e: HardStop, flags_path: Path | None = None, batch: list[Chapter] | None = None,
              boundary: int | None = None) -> None:
    ledger.stop_line(e.reason, e.session_id)
    e.logged = True
    if flags_path is not None:
        flags = [{**f, "chapter": f["chapter"] or boundary} for f in e.flags] if boundary else e.flags
        ledger.record_flags(flags_path, batch or [], flags, e.session_id)


USER_FILES = (TERMBASE_FILE, QUEUE_FILE, card.PLOT_FILE, card.CHARACTERS_FILE, termbase.CORE_FILE)  # hand edits live here


# Uncommitted translation files are drafts of a killed run and are thrown away. The термбаза, queue and карточка
# files may hold a hand edit, so the run refuses to start instead of discarding them.
def _discard_drafts(root: Path) -> list[str]:
    dirty = subprocess.run(["git", "status", "--porcelain", "--", *USER_FILES], cwd=root,
                           capture_output=True, text=True).stdout.strip()
    if dirty:
        raise HardStop("uncommitted changes in the термбаза, ядро, queue or карточка files, commit or revert your edits "
                       f"before running:\n{dirty[:500]}")
    out = subprocess.run(["git", "status", "--porcelain", "-z", "-uall", "--", OUT_DIR], cwd=root,
                         capture_output=True, text=True).stdout
    gone = []
    for entry in filter(None, out.split("\0")):
        status, path = entry[:2], entry[3:]
        if status == "??":
            (root / path).unlink(missing_ok=True)
        else:
            subprocess.run(["git", "reset", "-q", "--", path], cwd=root, capture_output=True)
            in_head = subprocess.run(["git", "cat-file", "-e", f"HEAD:{path}"], cwd=root,
                                     capture_output=True).returncode == 0
            if in_head:
                subprocess.run(["git", "checkout", "-q", "HEAD", "--", path], cwd=root, check=True,
                               capture_output=True)
            else:
                (root / path).unlink(missing_ok=True)
        gone.append(path)
    if gone:
        print("discarded uncommitted drafts of an interrupted run:\n" + "\n".join(f"    {p}" for p in gone))
    return gone


PLACEHOLDER = "<built from the previous answer>"


# Later messages depend on model answers, so only their argv is real; conditional steps are marked.
def _dry_run_batch(cfg: Config, root: Path, usage_path: Path, batch: list[Chapter],
                   translator_inv: engine.Invocation) -> None:
    engine.run(translator_inv, usage_path, dry_run=True)
    later = []
    if cfg.card_enabled:
        later += [("chronicler", ""), ("plot_shrink", " (only if the plot exceeds the limit)")]
    if cfg.term_check:
        later.append(("pravka", " (only for a глава with term violations)"))
    first = batch[0].global_number
    for b in range(cfg.arbiter_period, batch[-1].global_number + 1, cfg.arbiter_period):
        if b >= first:
            if cfg.arbiter_enabled:
                later += [("arbiter", f" (boundary {b:04d}, only with a non-empty queue)"),
                          ("retropravka", f" (boundary {b:04d}, only after an applied change)")]
            if cfg.notes_enabled:
                later.append(("note_reviewer", f" (boundary {b:04d}, only with new notes)"))
    for name, note in later:
        st = cfg.steps[name]
        print(f"    then {name}{note}:")
        engine.run(engine.build_invocation(name, st.role_file, st.model, st.effort, PLACEHOLDER, cwd=root, engine=st.engine),
                   usage_path, dry_run=True)


def run(cfg: Config, chapters: list[Chapter], root: Path | str, call=engine.run,
        limit_chapters: int | None = None, dry_run: bool = False,
        usage_path: Path | str | None = None, first: int | None = None, last: int | None = None,
        sleep=time.sleep, clock=time.time, limits=None) -> int:
    root, usage_path, step, style, limits = _context(cfg, root, usage_path, limits)
    if not dry_run:
        _discard_drafts(root)
    done = 0
    replay = _Replay(root, usage_path)
    step_call = lambda inv, extra: _call_step(call, inv, usage_path, extra, cfg, limits, sleep, clock, replay)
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
        if dry_run:
            terms = _load_termbase(root)
            inv = engine.build_invocation(
                "translator", step.role_file, step.model, step.effort,
                prompt.translator(style, batch, _previous(chapters, batch[0], root), terms,
                                  _load_card(cfg, root), _core(cfg, chapters, root, terms, batch[0].volume)[0]),
                cwd=root, engine=step.engine)
            _dry_run_batch(cfg, root, usage_path, batch, inv)
            done += len(batch)
            continue
        _redo_on_limit(lambda: _translate_batch(cfg, chapters, batch, root, step, style, step_call))
        done += len(batch)
        _periodic(cfg, chapters, root, batch[-1].global_number, step_call, style)
    return done


def _translate_batch(cfg: Config, chapters: list[Chapter], batch: list[Chapter], root: Path, step, style: str,
                     step_call) -> None:
    terms = _load_termbase(root)  # re-read every пачка: hand edits are picked up
    card_now = _load_card(cfg, root)
    core, core_text = _core(cfg, chapters, root, terms, batch[0].volume)
    inv = engine.build_invocation("translator", step.role_file, step.model, step.effort,
                                  prompt.translator(style, batch, _previous(chapters, batch[0], root), terms, card_now,
                                                    core), cwd=root, engine=step.engine)
    res = step_call(inv, {"batch": [c.global_number for c in batch]})
    ledger.step_line("translator", res)
    try:
        _accept(batch, res, root, terms,
                soft=lambda parsed: _soft_pass(cfg, batch, parsed, terms, root, style, step_call, core),
                core_text=core_text,
                common=termbase.Occurrences(chapters, cfg.common_word_chapters),
                chronicle=(lambda parsed: _chronicle(cfg, batch, parsed, card_now, root, step_call)) if card_now else None)
    except HardStop as e:
        _log_stop(e, root / "flags.jsonl", batch)
        raise


PROBE_DIR = "probe-output"


# The same steps as `run` up to the правка; no летописец, merge, queue or commit, so probes leave the main
# state untouched.
def probe(cfg: Config, chapters: list[Chapter], root: Path | str, volume: int, number: int, call=engine.run,
          usage_path: Path | str | None = None, out_dir: Path | str | None = None,
          sleep=time.sleep, clock=time.time, limits=None) -> Path:
    root, usage_path, step, style, limits = _context(cfg, root, usage_path, limits)
    ch = next((c for c in chapters if c.volume == volume and c.number == number), None)
    if ch is None:
        raise HardStop(f"probe: no глава {volume}/{number}")
    step_call = lambda inv, extra: _call_step(call, inv, usage_path, {**extra, "probe": True}, cfg, limits, sleep, clock)
    batch, terms = [ch], _load_termbase(root)
    core = _core(cfg, chapters, root, terms, volume)[0]  # not stored: a probe changes no state
    ledger.batch_line(batch)

    def work():
        inv = engine.build_invocation("translator", step.role_file, step.model, step.effort,
                                      prompt.translator(style, batch, _previous(chapters, ch, root), terms, card.Card(),
                                                        core), cwd=root, engine=step.engine)
        res = step_call(inv, {"batch": [ch.global_number]})
        ledger.step_line("translator", res)
        parsed, flags = _validate(batch, res,
                                  soft=lambda p: _soft_pass(cfg, batch, p, terms, root, style, step_call, core))
        return res, parsed, flags
    try:
        res, parsed, flags = _redo_on_limit(work)
    except HardStop as e:
        _log_stop(e)
        raise
    target = (Path(out_dir) if out_dir else root / PROBE_DIR) / f"volume {volume}"
    target.mkdir(parents=True, exist_ok=True)
    path = target / f"{number}.md"
    path.write_text(mechanics.render_md(ch.number, parsed[0]), encoding="utf-8")
    (target / f"{number}.flags.jsonl").unlink(missing_ok=True)
    if flags:
        ledger.record_flags(target / f"{number}.flags.jsonl", batch, flags, res.session_id)
        for each in flags:
            ledger.flag_line(each)
    ledger.chapter_line(ch, parsed[0].title)
    return path


def _periodic(cfg: Config, chapters: list[Chapter], root: Path, done_upto: int, step_call, style: str) -> None:
    todo: dict[int, list] = {b: [] for b in range(cfg.arbiter_period, done_upto + 1, cfg.arbiter_period)}
    for b in (arbiter.missing_boundaries(root, cfg.arbiter_period, done_upto) if cfg.arbiter_enabled else []):
        todo[b].append(lambda b=b: arbiter.run_boundary(cfg, chapters, root, b, step_call, style))
    for b in (notes.missing_boundaries(root, cfg.arbiter_period, done_upto) if cfg.notes_enabled else []):
        todo[b].append(lambda b=b: notes.run_boundary(cfg, chapters, root, b, done_upto, step_call, style))
    for boundary in sorted(todo):
        for step in todo[boundary]:
            try:
                _redo_on_limit(step)
            except HardStop as e:
                _log_stop(e, root / "flags.jsonl", [], boundary)
                raise


DATA_PATHS = (OUT_DIR, TERMBASE_FILE, QUEUE_FILE, card.PLOT_FILE, card.CHARACTERS_FILE, termbase.CORE_FILE,
              arbiter.ARBITER_DIR, notes.NOTES_DIR)
UNIT_KEYS = ("batch", "chapter", "boundary")


# Replay of finished sessions of an uncommitted unit (killed run, or a restart after a usage limit): a step is
# answered from the replay store (`engine.store`: the answer text by session id, next to usage.jsonl) when an earlier
# usage record has the same step, `input_hash` (role text + stdin), model, effort and unit keys. Records without
# `input_hash` are never replayed. Only successful, non-probe sessions made after the last commit of translation
# data, and not named in flags.jsonl (those caused a hard stop), are candidates.
# `used` holds the sessions replayed in this attempt (a retry of the same prompt must reach the engine); `live` holds
# those of real calls in this attempt (the chronicler retry would otherwise replay its own first answer). Both are
# cleared when the unit restarts. Any problem means "no replay": it never stops the run.
# Caution: after `git reset --hard` of a pipeline commit the sessions of the dropped unit are replay candidates again
# (their ts is newer than the last data commit); to redo a unit with fresh sessions use `git revert` or delete the
# files and commit.
class _Replay:
    def __init__(self, root: Path, usage_path: Path):
        self.root, self.usage_path = root, usage_path
        self.used: set[str] = set()
        self.live: set[str] = set()

    def reset(self) -> None:
        self.used.clear()
        self.live.clear()

    def find(self, inv: engine.Invocation, extra: dict) -> engine.Result | None:
        try:
            return self._find(inv, extra)
        except Exception:
            return None

    def _cutoff(self) -> datetime:
        git = lambda *a: subprocess.run(["git", "log", "-1", "--format=%cI", *a], cwd=self.root, capture_output=True,
                                        text=True, check=True).stdout.strip()
        return datetime.fromisoformat(git("--", *DATA_PATHS) or git())

    def _find(self, inv: engine.Invocation, extra: dict) -> engine.Result | None:
        cutoff = self._cutoff()
        flagged = {r.get("session_id") for r in _jsonl(self.root / "flags.jsonl")}
        want = engine.input_hash(inv)
        fits = []
        for r in _jsonl(self.usage_path):
            sid = r.get("session_id")
            if (sid and r.get("failure") is None and not r.get("probe") and r.get("step") == inv.step
                    and sid not in flagged | self.used | self.live
                    and r.get("input_hash") == want and r.get("engine") == inv.engine and r.get("model") == inv.model and r.get("effort") == inv.effort
                    and all(r.get(k) == extra.get(k) for k in UNIT_KEYS)
                    and datetime.fromisoformat(r["ts"]) > cutoff):
                fits.append((r["ts"], sid))
        for _, sid in sorted(fits, reverse=True):  # the latest answer first
            answer = engine.load_answer(self.usage_path, sid)
            if answer is not None:
                self.used.add(sid)
                return engine.Result(answer, sid, engine.Tokens(), 0, 0.0)
        return None


def _jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return [r for r in rows if isinstance(r, dict)]


# A usage-limit answer is discarded and the whole unit (пачка, boundary) is redone from fresh sessions after the
# reset: a half-done unit would mix sessions. Its finished steps are not redone: they are replayed (see `_Replay`).
def _call_step(call, inv, usage_path, extra, cfg, limits, sleep, clock, replay: _Replay | None = None) -> engine.Result:
    if replay and (hit := replay.find(inv, extra)):  # no engine call, so no limit gate and no usage record
        ledger.replay_line(inv.step, hit)
        return hit
    lim = _gate(_thresholds(cfg), limits, inv.engine, sleep, clock)
    res = _call_with_retry(call, inv, usage_path, {**extra, **_used_percent(lim)}, sleep)
    if replay and res.session_id:
        replay.live.add(res.session_id)
    if res.failure and res.failure.kind == "usage_limit":
        if replay:
            replay.reset()
        print(f"    usage limit hit mid-{inv.step}, unit discarded: {res.failure.message[:200]}", flush=True)
        _gate(_thresholds(cfg), limits, inv.engine, sleep, clock, refused=True)
        raise LimitRestart
    return res


def _used_percent(lim: engine.Limits | None) -> dict:
    if lim is None:  # limits unknown: the call is tried anyway
        return {}
    return {"usedPercent": {"5h": lim.primary.used_percent, "week": lim.secondary.used_percent}}


# The gate is one loop, before a call and after a usage-limit failure alike: read the limits of the step's engine;
# if both windows are under their thresholds, or the limits are unknown (never obtained: try the call, its answer
# carries the actual limits), go; otherwise print a ledger line, nap CHECK_EVERY
# and read again in waiting mode. The nap is cut into sleeps measured against the wall clock: time.sleep runs on the
# monotonic clock, which stops during system suspend, so after a resume the nap ends no later than CHECK_EVERY.
CHECK_EVERY = 300.0


# `limit` and `limit_week` are re-read from the config file at every gate check (before a call and after each nap), so
# they can be changed while the run is going. Only these two keys are read and checked (a role file or style.md
# edited mid-run does not matter); a file that cannot be read or parsed, or a missing or non-numeric threshold,
# stops the run. A Config without a source file (built in code) keeps its own values.
def _thresholds(cfg: Config):
    def read() -> dict[str, float]:
        if cfg.source is None:
            return cfg.limit_thresholds
        try:
            return config.load_thresholds(cfg.source)
        except (config.ConfigError, ValueError) as e:
            raise HardStop(f"pipeline.toml: {e}") from e
    return read


def _over(thresholds: dict[str, float], lim: engine.Limits, now: float) -> list:
    """Windows at or over their threshold; a window whose reset time has passed is reset, so not over."""
    return [(n, w) for n, w in lim.windows() if w.resets_at > now and w.used_percent >= thresholds[n]]


def _read(limits, engine_name: str, mode: str) -> engine.Limits | None:
    try:
        return limits(engine_name, mode)
    except engine.LimitReadError as e:  # unreadable limits are unknown: the call is tried, its answer carries them
        ledger.limit_unreadable_line(engine_name, str(e))
        return None


def _nap(sleep, clock) -> None:
    deadline = clock() + CHECK_EVERY
    while (left := deadline - clock()) > 0:
        sleep(min(CHECK_EVERY, left))


def _gate(thresholds, limits, engine_name: str, sleep, clock, refused: bool = False) -> engine.Limits | None:
    """`refused`: the engine just refused the call, so at least one nap precedes the next call."""
    lim = _read(limits, engine_name, engine.WAITING if refused else engine.BEFORE_CALL)
    while True:
        over = _over(thresholds(), lim, clock()) if lim else []
        if not over and not refused:
            return lim
        ledger.limit_wait_line(engine_name, lim, over, CHECK_EVERY)
        _nap(sleep, clock)
        refused = False
        lim = _read(limits, engine_name, engine.WAITING)


BACKOFF_FIRST, BACKOFF_MAX, PROGRESS_EVERY = 5.0, 60.0, 300.0


# Network/5xx failures are retried without a cap so the run outlives outages; the Engine itself never retries.
def _call_with_retry(call, inv, usage_path, extra, sleep) -> engine.Result:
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


def _core(cfg: Config, chapters: list[Chapter], root: Path, terms: termbase.Termbase,
          volume: int) -> tuple[list[termbase.Entry], str | None]:
    try:
        return termbase.volume_core(terms, root / termbase.CORE_FILE, chapters, volume, cfg.core_size)
    except termbase.TermbaseError as e:
        raise HardStop(f"ядро: {e}") from e


def _load_card(cfg: Config, root: Path) -> card.Card | None:
    if not cfg.card_enabled:
        return None
    try:
        return card.Card.load(root)
    except card.CardError as e:
        raise HardStop(f"card: {e}") from e


def _chronicle(cfg: Config, batch: list[Chapter], parsed: list[mirror.ParsedChapter], card_now: card.Card, root: Path,
               step_call) -> tuple[card.Card, list[dict]]:
    rows = card_now.find(prompt.original_text(batch))
    step, extra = cfg.steps["chronicler"], {"batch": [c.global_number for c in batch]}
    inv = engine.build_invocation("chronicler", step.role_file, step.model, step.effort,
                                  prompt.chronicler(card_now, rows, batch, parsed), cwd=root, engine=step.engine)
    new, err = None, ""
    for _ in range(2):
        res = step_call(inv, extra)
        ledger.step_line("chronicler", res)
        if res.failure:
            raise HardStop(f"chronicler engine {res.failure.kind}: {res.failure.message[:300]}", res.session_id)
        try:
            new = card_now.apply(*card.parse_answer(res.text))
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
                                      prompt.plot_shrink(new.plot, limit), cwd=root, engine=step.engine)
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


def _plan_terms(batch: list[Chapter], parsed: list[mirror.ParsedChapter], terms: termbase.Termbase,
                root: Path, common: termbase.Occurrences | None = None) -> tuple[dict[str, str], list[dict]]:
    by_id = {p.id: p for p in parsed}
    path = root / TERMBASE_FILE
    text = old_text = path.read_text(encoding="utf-8") if path.exists() else ""
    new_entries, queue, flags = [], [], []
    for ch in batch:
        p = by_id[ch.global_number]
        original = ch.title + "\n" + "\n".join(ch.paragraphs)
        added, queued_terms = termbase.merge(terms, termbase.filter_new_terms(p.new_terms, original, ch.global_number),
                                            common)
        new_entries += added
        queue += [termbase.queue_line(ch.global_number, kind, t) for _, t, kind in queued_terms]
        for before, after in termbase.merge_aliases(terms, p.aliases, original):
            if not any(after is e for e in new_entries):  # entries added by this пачка are not in the file yet
                try:
                    text = termbase.replace_line(text, before, after)
                except termbase.TermbaseError as e:
                    raise HardStop(f"termbase: {e}") from e
        for zh, ru, why in p.term_objections:
            problem = termbase.objection_problem(terms, zh, ru)
            if problem:
                flags.append(flag("bad_objection_line", ch.global_number, None, f"{problem}: {zh} — {ru} — {why}"))
            else:
                queue.append(termbase.queue_line(ch.global_number, "objection", f"{zh} — {ru} — {why}"))
    files = {}
    if new_entries:
        text = (text if not text or text.endswith("\n") else text + "\n") + "".join(e.line() + "\n" for e in new_entries)
    if text != old_text:
        files[TERMBASE_FILE] = text
    if queue:
        qpath = root / QUEUE_FILE
        old = qpath.read_text(encoding="utf-8") if qpath.exists() else ""
        files[QUEUE_FILE] = termbase.append_queue(old, queue)
    return files, flags


def _previous(chapters: list[Chapter], first: Chapter, root: Path) -> tuple[Chapter, str] | None:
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


def _soft_pass(cfg: Config, batch: list[Chapter], parsed: list[mirror.ParsedChapter], terms: termbase.Termbase,
               root: Path, style: str, step_call, core: list[termbase.Entry] = ()) -> list[dict]:
    by_id = {c.global_number: c for c in batch}
    flags: list[dict] = []
    for p in parsed:
        ch = by_id[p.id]
        found = checks.soft(p, ch, terms, terms=cfg.term_check)
        remarks = [r for r in map(_finding_remark, found) if r]
        if remarks:
            step = cfg.steps["pravka"]
            inv = engine.build_invocation("pravka", step.role_file, step.model, step.effort,
                                          prompt.pravka(style, terms, ch, p, remarks, core), cwd=root, engine=step.engine)
            res = step_call(inv, {"chapter": ch.global_number})
            ledger.step_line("pravka", res)
            if _apply_pravka(res, p, {n for n, _ in remarks}):
                found = checks.soft(p, ch, terms, terms=cfg.term_check)
        flags += [_finding_flag(f) for f in found]
    return flags


def _validate(batch: list[Chapter], res: engine.Result, soft=None) -> tuple[list[mirror.ParsedChapter], list[dict]]:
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
    bad = [flag(check, p.id, None, line) for p in parsed for check, line in p.bad]
    return parsed, bad + (soft(parsed) if soft else [])


def _accept(batch: list[Chapter], res: engine.Result, root: Path, terms: termbase.Termbase | None = None,
            soft=None, chronicle=None, core_text: str | None = None,
            common: termbase.Occurrences | None = None) -> None:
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
    try:
        term_files, term_flags = _plan_terms(batch, parsed, terms or termbase.Termbase(), root, common)
    except HardStop as e:  # same as the chronicler: keep the soft флаги already collected
        e.flags = soft_flags + e.flags
        e.session_id = e.session_id or sid  # the translator answer caused it: it must not be replayed again
        raise
    soft_flags += term_flags
    if core_text is not None:  # the ядро of the volume is fixed by the commit of its first пачка
        term_files[termbase.CORE_FILE] = core_text
    if soft_flags:  # before the commit, so a crash in between keeps them; they never go into the md
        ledger.record_flags(root / "flags.jsonl", batch, soft_flags, sid)
        for each in soft_flags:
            ledger.flag_line(each)
    by_id = {p.id: p for p in parsed}
    a, b = batch[0], batch[-1]
    msg = f"translate: volume {a.volume}, glavy {a.number}-{b.number} (#{a.global_number}-{b.global_number})"
    tmp = Path(tempfile.mkdtemp(prefix=".pipeline-tmp-", dir=root))
    placed: list[Path] = []
    saved = {f: (root / f).read_bytes() if (root / f).exists() else None for f in USER_FILES}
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
        for f, text in term_files.items():
            (root / f).write_text(text, encoding="utf-8")
        files += list(term_files)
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
        for f, old in saved.items():  # undo the termbase, queue and карточка writes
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
