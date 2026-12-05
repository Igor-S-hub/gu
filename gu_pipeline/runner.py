"""Run loop (ticket 02 scope): переводчик -> hard checks -> mechanics -> write files -> commit.

Later tickets add the limit gate, soft checks, правка, летописец, merge and periodic steps.
Git and the translation files are the only state: the next глава is the first without a file.
Nothing is written until the whole пачка passed the hard checks, so a stop leaves nothing behind.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from . import batcher, checks, engine, ledger, mechanics, mirror, prompt
from .config import Config
from .corpus import Chapter

OUT_DIR = "translation/ru"


class HardStop(Exception):
    """A hard failure: the run stops and the uncommitted пачка is discarded."""

    def __init__(self, reason: str, session_id: str | None = None):
        super().__init__(f"{reason} (session_id {session_id})")
        self.reason, self.session_id = reason, session_id


def out_path(root: Path, ch: Chapter) -> Path:
    return root / OUT_DIR / f"volume {ch.volume}" / f"{ch.number}.md"


def pending(chapters: list[Chapter], root: Path) -> list[Chapter]:
    """Глав from the first one without a translation file."""
    for i, ch in enumerate(chapters):
        if not out_path(root, ch).exists():
            return chapters[i:]
    return []


def run(cfg: Config, chapters: list[Chapter], root: Path | str, call=engine.run,
        limit_chapters: int | None = None, dry_run: bool = False,
        usage_path: Path | str | None = None) -> int:
    """Translate пачка by пачка. Returns the number of глав translated. Raises HardStop."""
    root = Path(root)
    usage_path = Path(usage_path) if usage_path else root / "usage.jsonl"
    step = cfg.steps["translator"]
    style = cfg.style.read_text(encoding="utf-8")
    done = 0
    for batch in batcher.batches(pending(chapters, root), cfg.batch_hanzi):
        if limit_chapters is not None and done >= limit_chapters:
            break
        ledger.batch_line(batch)
        inv = engine.build_invocation("translator", step.role_file, step.model, step.effort,
                                      prompt.translator(style, batch), cwd=root)
        if dry_run:
            engine.run(inv, usage_path, dry_run=True)
            done += len(batch)
            continue
        extra = {"batch": [c.global_number for c in batch]}
        res = call(inv, usage_path, extra=extra)
        ledger.step_line("translator", res)
        try:
            _accept(batch, res, root)
        except HardStop as e:
            ledger.stop_line(e.reason, e.session_id)
            ledger.record_stop(root / "failures.jsonl", batch, e.reason, e.session_id)
            raise
        done += len(batch)
    return done


def _accept(batch: list[Chapter], res: engine.Result, root: Path) -> None:
    sid = res.session_id
    if res.failure:
        raise HardStop(f"engine {res.failure.kind}: {res.failure.message[:300]}", sid)
    try:
        parsed = mirror.parse(res.text)
    except mirror.ParseError as e:
        raise HardStop(f"parse: {e}", sid) from e
    found = checks.hard(parsed, batch)
    if found:
        raise HardStop("hard checks: " + "; ".join(
            f"{f.check} глава {f.chapter} {f.detail}".strip() for f in found[:10]), sid)
    by_id = {p.id: p for p in parsed}
    files = []
    for ch in batch:
        path = out_path(root, ch)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(mechanics.render_md(ch.number, by_id[ch.global_number]), encoding="utf-8")
        files.append(str(path.relative_to(root)))
    a, b = batch[0], batch[-1]
    msg = f"translate: volume {a.volume}, glavy {a.number}-{b.number} (#{a.global_number}-{b.global_number})"
    try:
        subprocess.run(["git", "add", "--", *files], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", msg, "--", *files], cwd=root, check=True,
                       capture_output=True)
    except subprocess.CalledProcessError as e:
        raise HardStop(f"git: {e.stderr.decode(errors='replace')[:300]}", sid) from e
    for ch in batch:
        ledger.chapter_line(ch, by_id[ch.global_number].title)
