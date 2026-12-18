"""Legacy rollout replay reading. Removed when the replay store arrives (ticket 03)."""
from __future__ import annotations

import glob
import json
from pathlib import Path

from .types import Invocation

# Rollout files (`~/.codex/sessions/YYYY/MM/DD/rollout-<timestamp>-<session_id>.jsonl`) hold one JSON object per
# line. The prompt is the single `response_item` with payload type `message` and role `user`, whose `content` is one
# `input_text` part carrying the stdin of `codex exec` byte for byte. The answer is `event_msg` `task_complete` with
# `last_agent_message`; it is null for an empty answer, and then the `final_answer` assistant message holds "".
SESSIONS_DIR = Path("~/.codex/sessions").expanduser()


# (prompt, final answer) of a finished session, or None when the rollout is missing, unreadable, of an unexpected
# shape or has no `task_complete`. Never raises.
def read_rollout(session_id: str | None, sessions_dir: Path | str | None = None) -> tuple[str, str] | None:
    got = read_session(session_id, sessions_dir)
    return got[:2] if got else None


# Codex stores the `model_instructions_file` text in `session_meta.payload.base_instructions.text`, without its
# trailing whitespace (verified on real rollouts of every step). Same as `read_rollout`, plus that text (None when absent).
def read_session(session_id: str | None, sessions_dir: Path | str | None = None) -> tuple[str, str, str | None] | None:
    try:
        if not session_id:
            return None
        found = glob.glob(f"{glob.escape(str(sessions_dir or SESSIONS_DIR))}/*/*/*/rollout-*-{glob.escape(session_id)}.jsonl")
        if len(found) != 1:
            return None
        prompts, answer, final_texts, role = [], None, [], None
        with open(found[0], encoding="utf-8") as f:
            for line in f:
                ev = json.loads(line)
                p = ev["payload"]
                if ev["type"] == "session_meta":
                    base = p.get("base_instructions")
                    text = base.get("text") if isinstance(base, dict) else None
                    role = text if isinstance(text, str) else None
                if ev["type"] == "response_item" and p.get("type") == "message" and p.get("role") == "user":
                    prompts.append(p["content"])
                elif ev["type"] == "response_item" and p.get("type") == "message" and p.get("role") == "assistant" \
                        and p.get("phase") == "final_answer":
                    final_texts = [c["text"] for c in p["content"] if c["type"] == "output_text"]
                elif ev["type"] == "event_msg" and p.get("type") == "task_complete":
                    answer = p["last_agent_message"]
                    if answer is None and final_texts == [""]:
                        answer = ""
        if len(prompts) != 1 or len(prompts[0]) != 1 or prompts[0][0]["type"] != "input_text" \
                or not isinstance(answer, str) or not isinstance(prompts[0][0]["text"], str):
            return None
        return prompts[0][0]["text"], answer, role
    except Exception:  # replay is an optimisation: any oddity means a real call
        return None


# Text of the role file of an invocation, stripped like Codex stores it; None when it cannot be read.
def role_text(inv: Invocation) -> str | None:
    try:
        return Path(inv.role_file).read_text(encoding="utf-8").strip()
    except Exception:
        return None
