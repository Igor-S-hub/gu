"""Replay store: the answer text of every successful real call, keyed by session id, next to `usage.jsonl`."""
from __future__ import annotations

import hashlib
from pathlib import Path

from .types import Invocation

STORE_DIRNAME = ".answers"  # gitignored


def store_dir(usage_path: Path | str) -> Path:
    return Path(usage_path).parent / STORE_DIRNAME


# sha256 of the role text (trailing whitespace stripped) + NUL + stdin; None when the role file cannot be read.
def input_hash(inv: Invocation) -> str | None:
    role = role_text(inv)
    if role is None:
        return None
    return hashlib.sha256((role + "\0" + inv.stdin).encode("utf-8")).hexdigest()


# Text of the role file of an invocation, without trailing whitespace; None when it cannot be read.
def role_text(inv: Invocation) -> str | None:
    try:
        return Path(inv.role_file).read_text(encoding="utf-8").rstrip()
    except Exception:
        return None


def save_answer(usage_path: Path | str, session_id: str, text: str) -> None:
    d = store_dir(usage_path)
    d.mkdir(exist_ok=True)
    with open(d / f"{session_id}.txt", "w", encoding="utf-8", newline="") as f:
        f.write(text)


# The stored answer of a session, or None when absent or unreadable. Never raises.
def load_answer(usage_path: Path | str, session_id: str | None) -> str | None:
    try:
        if not session_id or "/" in session_id or "\\" in session_id or session_id.startswith("."):
            return None
        with open(store_dir(usage_path) / f"{session_id}.txt", encoding="utf-8", newline="") as f:
            return f.read()
    except Exception:
        return None
