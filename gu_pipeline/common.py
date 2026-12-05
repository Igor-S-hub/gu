"""Shared by the runner and the periodic steps: HardStop, флаг records, file locations."""

from __future__ import annotations

from pathlib import Path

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
