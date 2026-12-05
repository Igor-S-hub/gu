"""Engine: the only module that talks to Codex: `codex exec` and `codex app-server` (codex-cli 0.174.0).

Builds a stripped-down invocation (read-only sandbox, features off, no environment
context, no project docs, no memories, no web search; role via `model_instructions_file`),
runs it with the message on stdin, parses `--json`, classifies failures and appends one
record per call to `usage.jsonl`. It never retries: the caller decides.

Observed `--json` event stream (one JSON object per stdout line):

    {"type":"thread.started","thread_id":"<uuid>"}                  -> session_id
    {"type":"item.completed","item":{"type":"error","message":..}}  -> non-fatal warning
    {"type":"turn.started"}
    {"type":"item.completed","item":{"id":"item_1","type":"agent_message","text":"..."}}  -> answer
    {"type":"turn.completed","usage":{"input_tokens":N,"cached_input_tokens":N,
        "cache_write_input_tokens":N,"output_tokens":N,"reasoning_output_tokens":N}}
    {"type":"error","message":..} + {"type":"turn.failed","error":{"message":..}}  -> failure

Limit read (`codex app-server`, JSON-RPC lines on stdio, verified read-only against the real server):

    -> {"id":1,"method":"initialize","params":{"clientInfo":{"name":..,"title":..,"version":..}}}
    -> {"method":"initialized"}
    -> {"id":2,"method":"account/rateLimits/read"}
    <- {"id":2,"result":{"rateLimits":{"primary":{"usedPercent":2,"windowDurationMins":300,
        "resetsAt":1796528152},"secondary":{"usedPercent":0,"windowDurationMins":10080,
        "resetsAt":1796988206},"credits":{..},"planType":"plus",..},"rateLimitResetCredits":{..},..}}

Observed 2026-12-05 (one read-only call, real server, plan plus): the response above with
primary 2% / 300 min and secondary 0% / 10080 min.
`resetsAt` is epoch seconds. Only `account/rateLimits/read` is ever sent: the reset-credit
data in the response is ignored and no method that could spend a credit is ever called.

Findings (CLI 0.174.0, ChatGPT account):
- `--strict-config` is adopted: unknown config keys fail the call, auth and the project
  `.codex/config.toml` keep working.
- `--ignore-user-config` is NOT adopted: it dropped the global config (input grew to ~16K
  tokens and more tools appeared); the explicit overrides below are used instead.
- Several `--disable` names from the spec are stale in this version (shell, apply_patch,
  browser, skill_search); the real names are used. Even so, `exec`, `wait`,
  `request_user_input*` and the `collaboration.*` tools stay exposed: no known switch removes
  them. The "no tools" test is therefore an expected failure (xfail).
"""

from __future__ import annotations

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
    """`-c`/`--disable` flags accepted by both `codex exec` and `codex debug prompt-input`."""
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
    """Render the same invocation with `codex debug prompt-input` (free, no model call)."""
    shared: list[str] = []
    for i, a in enumerate(inv.argv):
        if a in ("-c", "--disable"):
            shared += inv.argv[i:i + 2]
    return ["codex", "debug", "prompt-input", *shared, inv.stdin]


def parse_events(stdout: str) -> tuple[str | None, str | None, Tokens, str | None]:
    """Return (answer text, session_id, tokens, error message) from the `--json` stream."""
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
    """Parse the `account/rateLimits/read` response (the JSON-RPC message with `result`)."""
    try:
        rl = response["result"]["rateLimits"]
        wins = [Window(rl[k]["usedPercent"], rl[k]["windowDurationMins"], rl[k]["resetsAt"])
                for k in ("primary", "secondary")]
    except (KeyError, TypeError) as e:
        raise LimitReadError(f"unexpected rate limits response: {str(response)[:300]}") from e
    return Limits(*wins)


def read_limits(timeout: float = 60) -> Limits:
    """Read both usage windows through `codex app-server`. Read only; never touches credits."""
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


def run(inv: Invocation, usage_path: Path | str = "usage.jsonl", dry_run: bool = False,
        extra: dict | None = None, timeout: float | None = DEFAULT_TIMEOUT) -> Result | None:
    """Run one call. Failures are returned in `Result.failure`, never retried or raised."""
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
