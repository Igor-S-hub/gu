"""Shared by the runner and the periodic steps: HardStop, флаг records, file locations."""

from __future__ import annotations

import subprocess
from pathlib import Path

from . import engine, ledger
from .corpus import Chapter

OUT_DIR = "translation/ru"
TERMBASE_FILE = "termbase.txt"
QUEUE_FILE = "arbiter-queue.txt"


class HardStop(Exception):
    """A hard failure: the run stops and the uncommitted пачка is discarded."""

    def __init__(self, reason: str, session_id: str | None = None, flags: list[dict] | None = None):
        super().__init__(f"{reason} (session_id {session_id})")
        self.reason, self.session_id = reason, session_id
        # one dict per defect: check, chapter (None = whole пачка), n, excerpt
        self.flags = flags or [flag(reason.split(":")[0], None, None, reason)]


def flag(check: str, chapter: int | None, n: int | None, excerpt: str) -> dict:
    return {"check": check, "chapter": chapter, "n": n, "excerpt": excerpt[:300]}


def out_path(root: Path, ch: Chapter) -> Path:
    return root / OUT_DIR / f"volume {ch.volume}" / f"{ch.number}.md"


def missing_boundaries(root: Path, period: int, done_upto: int, report_path) -> list[int]:
    """Passed boundaries (multiples of `period` up to the last committed глава number) without a report file."""
    return [b for b in range(period, done_upto + 1, period) if not (root / report_path(b)).exists()]


def ask_twice(step_name: str, cfg, root: Path, message: str, ids: set[int], step_call, boundary: int,
              parse, error_cls):
    """One periodic-step call whose answer must parse: retried once, then HardStop. Returns (*parsed, session_id)."""
    step = cfg.steps[step_name]
    inv = engine.build_invocation(step_name, step.role_file, step.model, step.effort, message, cwd=root)
    err = ""
    for _ in range(2):
        res = step_call(inv, {"boundary": boundary})
        ledger.step_line(step_name, res)
        if res.failure:
            raise HardStop(f"{step_name} engine {res.failure.kind}: {res.failure.message[:300]}", res.session_id)
        try:
            return (*parse(res.text, ids), res.session_id)
        except error_cls as e:
            err = str(e)
    raise HardStop(f"{step_name}: unparseable answer twice ({err})", res.session_id)


def flags_report(flags: list[dict]) -> list[str]:
    """The `## Флаги` section of a periodic report; empty without флаги."""
    if not flags:
        return []
    return ["## Флаги", "", *(f"- глава №{f['chapter']} {f['check']}: {f['excerpt'][:120]}" for f in flags), ""]


def emit_flags(root: Path, flags: list[dict], sid: str | None) -> None:
    """Record флаги in flags.jsonl and print them (periodic steps: no пачка, the флаг carries its глава)."""
    if flags:
        ledger.record_flags(root / "flags.jsonl", [], flags, sid)
    for fl in flags:
        ledger.flag_line(fl)


def commit_files(root: Path, contents: dict[str, str], msg: str, sid: str | None) -> None:
    """Write all files and commit them together; on any failure restore every file and stage nothing."""
    saved = {f: (root / f).read_bytes() if (root / f).exists() else None for f in contents}
    try:
        for f, text in contents.items():
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            (root / f).write_text(text, encoding="utf-8")
        subprocess.run(["git", "add", "--", *contents], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", msg, "--", *contents], cwd=root, check=True, capture_output=True)
    except (subprocess.CalledProcessError, OSError) as e:
        for f, old in saved.items():
            if old is None:
                (root / f).unlink(missing_ok=True)
            else:
                (root / f).write_bytes(old)
        subprocess.run(["git", "reset", "-q", "--", *contents], cwd=root, capture_output=True)
        detail = e.stderr.decode(errors="replace") if isinstance(e, subprocess.CalledProcessError) else str(e)
        raise HardStop(f"commit: {detail[:300]}", sid) from e
