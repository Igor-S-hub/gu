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


def record_flags(path: Path, batch: list[Chapter], flags: list[dict], session_id: str | None) -> None:
    """Append one record per hard defect to `flags.jsonl`: глава, check, [n], excerpt, session_id."""
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(path, "a", encoding="utf-8") as f:
        for fl in flags:
            rec = {"ts": ts, "chapter": batch[0].global_number if fl["chapter"] is None else fl["chapter"],
                   "check": fl["check"], "n": fl["n"], "excerpt": fl["excerpt"], "session_id": session_id}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def flag_line(fl: dict) -> None:
    n = "" if fl["n"] is None else f" [{fl['n']}]"
    print(f"ФЛАГ: глава №{fl['chapter']} {fl['check']}{n} {fl['excerpt'][:120]}")


def wait_line(total_seconds: float) -> None:
    minutes = int(total_seconds // 60)
    print(f"{minutes // 60:02d}:{minutes % 60:02d} total_wait_time", flush=True)


def limit_wait_line(name: str, used: float, resets_at: float, until: float) -> None:
    fmt = lambda t: datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M")
    print(f"ЛИМИТ: окно {name} {used:g}%, сброс {fmt(resets_at)}, ждём до {fmt(until)}", flush=True)
