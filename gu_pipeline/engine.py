from __future__ import annotations

import glob
import json
import re
import shlex
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .config import check_effort

# Observed on codex-cli 0.174.0. `codex exec --json` prints one event per line: `thread.started` (thread_id =
# session_id), `item.completed` with an `agent_message` (the answer), `turn.completed` with `usage`, and `error` +
# `turn.failed` on failure. Limits come from `codex app-server` (JSON-RPC on stdio): initialize, initialized, then
# `account/rateLimits/read`, whose `result.rateLimits.primary/secondary` hold usedPercent, windowDurationMins and
# resetsAt (epoch seconds).
# Rollout files (`~/.codex/sessions/YYYY/MM/DD/rollout-<timestamp>-<session_id>.jsonl`) hold one JSON object per
# line. The prompt is the single `response_item` with payload type `message` and role `user`, whose `content` is one
# `input_text` part carrying the stdin of `codex exec` byte for byte. The answer is `event_msg` `task_complete` with
# `last_agent_message`; it is null for an empty answer, and then the `final_answer` assistant message holds "".
# `--strict-config` is used: typos in overrides fail the call. `--ignore-user-config` is not: it drops the global
# config, the input grows to ~16K tokens and more tools appear. `exec`, `wait`, `request_user_input*` and
# `collaboration.*` stay exposed: no known switch removes them, so the "no tools" test is an xfail.

DISABLED_FEATURES = [
    "shell_tool", "unified_exec", "apply_patch_freeform", "browser_use", "browser_use_external",
    "computer_use", "goals", "plugins", "skill_search", "sleep_tool", "tool_suggest", "hooks",
    # not in the spec list; removes more tools in 0.174.0
    "code_mode_host", "multi_agent", "multi_agent_v2", "apps",
]

CONFIG_OVERRIDES = [
    "include_apps_instructions=false",
    "include_collaboration_mode_instructions=false",
    "include_permissions_instructions=false",
    "include_environment_context=false",
    "project_doc_max_bytes=0",
    "memories.use_memories=false",
    'web_search="disabled"',
]


@dataclass(frozen=True)
class Invocation:
    step: str
    model: str
    effort: str
    argv: list[str]
    stdin: str


@dataclass
class Tokens:
    input: int = 0
    cached: int = 0
    output: int = 0
    reasoning: int = 0


@dataclass
class Failure:
    kind: str  # "network" | "usage_limit" | "other"
    message: str
    reset_at: str | None = None  # text after "try again at", when present


@dataclass
class Result:
    text: str | None
    session_id: str | None
    tokens: Tokens
    exit_code: int
    duration: float
    failure: Failure | None = None
    stderr: str = ""


def shared_overrides(role_file: Path, effort: str) -> list[str]:
    args: list[str] = []
    for c in [f"model_reasoning_effort={check_effort(effort)}",
              f"model_instructions_file={Path(role_file).resolve()}", *CONFIG_OVERRIDES]:
        args += ["-c", c]
    for f in DISABLED_FEATURES:
        args += ["--disable", f]
    return args


def build_invocation(step: str, role_file: Path, model: str, effort: str, message: str,
                     cwd: Path | str = ".") -> Invocation:
    argv = ["codex", "exec", "--strict-config", "--json", "-m", model, "-s", "read-only",
            "-C", str(Path(cwd).resolve()), *shared_overrides(role_file, effort)]
    return Invocation(step, model, effort, argv, message)


def prompt_input_argv(inv: Invocation) -> list[str]:
    shared: list[str] = []
    for i, a in enumerate(inv.argv):
        if a in ("-c", "--disable"):
            shared += inv.argv[i:i + 2]
    return ["codex", "debug", "prompt-input", *shared, inv.stdin]


def parse_events(stdout: str) -> tuple[str | None, str | None, Tokens, str | None]:
    text = session_id = error = None
    tokens = Tokens()
    for line in stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        kind = ev.get("type")
        if kind == "thread.started":
            session_id = ev.get("thread_id")
        elif kind == "item.completed" and ev.get("item", {}).get("type") == "agent_message":
            text = ev["item"].get("text")  # the last agent message is the answer
        elif kind == "turn.completed":
            u = ev.get("usage", {})
            tokens = Tokens(u.get("input_tokens", 0), u.get("cached_input_tokens", 0),
                            u.get("output_tokens", 0), u.get("reasoning_output_tokens", 0))
        elif kind == "turn.failed":
            error = ev.get("error", {}).get("message", "turn failed")
        elif kind == "error" and error is None:
            error = ev.get("message")
    return text, session_id, tokens, error


_LIMIT = re.compile(r"usage limit|rate limit|limit reached|quota", re.I)
_RESET = re.compile(r"try again (?:at|in) ([^.\n]+)", re.I)
_NETWORK = re.compile(r"\b(?:http|status|error)[ :]*5\d\d\b|\b5\d\d (?:internal|bad gateway|service|gateway)|"
                      r"stream (?:disconnected|error|closed)|connection (?:reset|refused|closed|error)|"
                      r"network error|timed out|timeout|error sending request|"
                      r"temporarily unavailable|overloaded|dns", re.I)


def classify_failure(message: str) -> Failure:
    if _LIMIT.search(message):
        m = _RESET.search(message)
        return Failure("usage_limit", message, m.group(1).strip() if m else None)
    if _NETWORK.search(message):
        return Failure("network", message)
    return Failure("other", message)


@dataclass(frozen=True)
class Window:
    used_percent: float
    window_mins: int
    resets_at: float  # epoch seconds


@dataclass(frozen=True)
class Limits:
    primary: Window    # 5 hours
    secondary: Window  # week

    def windows(self) -> list[tuple[str, Window]]:
        return [("5h", self.primary), ("week", self.secondary)]


class LimitReadError(Exception):
    pass


def parse_rate_limits(response: dict) -> Limits:
    try:
        rl = response["result"]["rateLimits"]
        wins = [Window(rl[k]["usedPercent"], rl[k]["windowDurationMins"], rl[k]["resetsAt"])
                for k in ("primary", "secondary")]
    except (KeyError, TypeError) as e:
        raise LimitReadError(f"unexpected rate limits response: {str(response)[:300]}") from e
    return Limits(*wins)


# Only `account/rateLimits/read` is ever sent: the reset-credit data is ignored and nothing that could spend a
# credit is called.
def read_limits(timeout: float = 60) -> Limits:
    msgs = [{"id": 1, "method": "initialize",
             "params": {"clientInfo": {"name": "gu_pipeline", "title": "gu_pipeline", "version": "0"}}},
            {"method": "initialized"},
            {"id": 2, "method": "account/rateLimits/read"}]
    try:
        proc = subprocess.Popen(["codex", "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True)
    except OSError as e:
        raise LimitReadError(str(e)) from e
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    try:
        proc.stdin.write("".join(json.dumps(m) + "\n" for m in msgs))
        proc.stdin.flush()  # keep stdin open until the answer arrives
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == 2:
                if "error" in msg:
                    raise LimitReadError(str(msg["error"])[:300])
                return parse_rate_limits(msg)
        raise LimitReadError("app-server closed without answering (or timed out)")
    except OSError as e:
        raise LimitReadError(str(e)) from e
    finally:
        timer.cancel()
        proc.kill()
        proc.wait()


def append_usage(path: Path, inv: Invocation, res: Result, extra: dict | None = None) -> None:
    record = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **(extra or {}),
        "step": inv.step, "model": inv.model, "effort": inv.effort,
        "input_tokens": res.tokens.input, "cached_input_tokens": res.tokens.cached,
        "output_tokens": res.tokens.output, "reasoning_output_tokens": res.tokens.reasoning,
        "duration_s": round(res.duration, 2), "exit_code": res.exit_code,
        "session_id": res.session_id,
        "failure": res.failure.kind if res.failure else None,
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


DEFAULT_TIMEOUT = 3600  # seconds; a hung call counts as a network failure


# Failures are returned in `Result.failure`, never retried: the caller decides.
def run(inv: Invocation, usage_path: Path | str = "usage.jsonl", dry_run: bool = False,
        extra: dict | None = None, timeout: float | None = DEFAULT_TIMEOUT) -> Result | None:
    if dry_run:
        print(shlex.join(inv.argv) + "  <<< " + repr(inv.stdin[:80]))
        return None
    start = time.monotonic()
    try:
        proc = subprocess.run(inv.argv, input=inv.stdin, capture_output=True, text=True, timeout=timeout)
        code, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as e:
        code, out, err = -1, _text(e.stdout), f"timed out after {timeout}s"
    text, session_id, tokens, error = parse_events(out)
    failure = None
    if code != 0 or error or text is None:
        failure = classify_failure(error or err or "no answer")
    res = Result(None if failure else text, session_id, tokens, code,
                 time.monotonic() - start, failure, err)
    append_usage(Path(usage_path), inv, res, extra)
    return res


def _text(x) -> str:
    return x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "")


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


# Text of the role file an invocation passes via `model_instructions_file`, stripped like Codex stores it; None when
# it cannot be read.
def role_text(inv: Invocation) -> str | None:
    try:
        prefix = "model_instructions_file="
        path = next(a[len(prefix):] for a in inv.argv if a.startswith(prefix))
        return Path(path).read_text(encoding="utf-8").strip()
    except Exception:
        return None
