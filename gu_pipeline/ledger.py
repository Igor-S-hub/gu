"""Ledger: stdout progress lines (пачка/глава unindented, steps indented by 4) and failure records.

`usage.jsonl` itself is appended by the Engine.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .corpus import Chapter
from .engine import Result


def batch_line(batch: list[Chapter]) -> None:
    a, b = batch[0], batch[-1]
    print(f"Пачка: том {a.volume}, главы {a.number}-{b.number} "
          f"(№{a.global_number}-{b.global_number}), {sum(c.hanzi for c in batch)} иероглифов")


def step_line(step: str, res: Result) -> None:
    t = res.tokens
    print(f"    {step}: {res.duration:.1f}s, tokens in {t.input} (cached {t.cached}) "
          f"out {t.output} (reasoning {t.reasoning}), session_id {res.session_id}")


def chapter_line(ch: Chapter, title: str) -> None:
    print(f"Глава {ch.number} (том {ch.volume}, №{ch.global_number}): {title}")


def stop_line(reason: str, session_id: str | None) -> None:
    print(f"СТОП: {reason} (session_id {session_id})")


def record_stop(path: Path, batch: list[Chapter], reason: str, session_id: str | None) -> None:
    rec = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "chapters": [c.global_number for c in batch], "reason": reason, "session_id": session_id}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
