from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .types import Invocation, Result


def append_usage(path: Path, inv: Invocation, res: Result, extra: dict | None = None,
                 replay_hash: str | None = None) -> None:
    record = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **(extra or {}),
        "step": inv.step, "engine": inv.engine, "model": inv.model, "effort": inv.effort,
        "input_tokens": res.tokens.input, "cached_input_tokens": res.tokens.cached,
        "output_tokens": res.tokens.output, "reasoning_output_tokens": res.tokens.reasoning,
        "duration_s": round(res.duration, 2), "exit_code": res.exit_code,
        "session_id": res.session_id,
        "failure": res.failure.kind if res.failure else None,
    }
    if replay_hash is not None:
        record["input_hash"] = replay_hash
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
