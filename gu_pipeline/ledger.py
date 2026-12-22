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


def replay_line(step: str, res: Result) -> None:
    print(f"    {step}: replayed from finished session_id {res.session_id}", flush=True)


def chapter_line(ch: Chapter, title: str) -> None:
    print(f"Глава {ch.number} (том {ch.volume}, №{ch.global_number}): {title}")


def stop_line(reason: str, session_id: str | None) -> None:
    print(f"СТОП: {reason} (session_id {session_id})")


def record_flags(path: Path, batch: list[Chapter], flags: list[dict], session_id: str | None) -> None:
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


def limit_unreadable_line(engine: str, reason: str) -> None:
    print(f"ЛИМИТ: {engine}: не прочитан ({reason}), пробуем вызов", flush=True)


def limit_wait_line(engine: str, lim, over: list, nap: float) -> None:
    """One line per nap of the limit gate. `lim` is None when no limits were ever obtained (only after a refusal); `lim.stale` marks the last known ones; `over` the windows at or over."""
    fmt = lambda t: datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M")
    if lim is None:
        state = "лимиты неизвестны"
    elif over:
        state = ", ".join(f"окно {n} {w.used_percent:g}%, сброс {fmt(w.resets_at)}" for n, w in over)
    else:
        state = "вызов отклонён при лимитах ниже порога"
    if lim is not None and lim.stale:
        state += f" (устарело, {lim.stale})"
    print(f"ЛИМИТ: {engine}: {state}, ждём {nap / 60:g} мин", flush=True)
