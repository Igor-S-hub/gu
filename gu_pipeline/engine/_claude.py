from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from ._proc import run_process
from .types import Failure, Invocation, Limits, Result, Tokens

# Observed on claude 2.1.352 (fixtures in tests/fixtures/claude). `claude -p --output-format stream-json --verbose`
# prints one JSON object per line: `system`/`init` (session_id, also with --no-session-persistence), `assistant`,
# `rate_limit_event` (rate_limit_info.unifiedWindows.five_hour / seven_day: utilization 0..1, resetsAt epoch s;
# normally one per call, but the docs only promise it on a status change) and `result` (result = the answer text,
# is_error, usage). `--bare` is not used: it ignores OAuth. `ANTHROPIC_MODEL` and `CLAUDE_CODE_EFFORT_LEVEL` override
# --model/--effort, so they are removed from the child environment. An unknown --effort value only prints a warning
# on stderr and the CLI runs at the default effort: that is turned into a failure here.
# The limit-hit text ("You've hit your session limit · resets 3pm") comes from the docs, not reproduced.
# Parsing is strict: any other shape is a failure of kind `other`, never a guessed answer.

REMOVED_ENV = ("CLAUDE_CODE_EFFORT_LEVEL", "ANTHROPIC_MODEL")


def build_argv(role_file: Path, model: str, effort: str, cwd: Path | str) -> list[str]:
    # `cwd` is unused: claude has no working-directory flag, and the isolation flags make the call independent of it.
    return ["claude", "-p", "--output-format", "stream-json", "--verbose", "--model", model, "--effort", effort,
            "--system-prompt-file", str(Path(role_file).resolve()), "--tools", "", "--setting-sources", "",
            "--strict-mcp-config", "--no-session-persistence"]


class UnexpectedOutput(ValueError):
    pass


def _num(obj: dict, key: str, where: str) -> int:
    v = obj.get(key)
    if not isinstance(v, int) or isinstance(v, bool):
        raise UnexpectedOutput(f"{where}.{key} is not an integer: {v!r}")
    return v


def _tokens(usage) -> Tokens:
    if not isinstance(usage, dict):
        raise UnexpectedOutput("result.usage is missing")
    cached = _num(usage, "cache_read_input_tokens", "usage")
    total_in = _num(usage, "input_tokens", "usage") + _num(usage, "cache_creation_input_tokens", "usage") + cached
    details = usage.get("output_tokens_details")
    if not isinstance(details, dict):
        raise UnexpectedOutput("usage.output_tokens_details is missing")
    return Tokens(total_in, cached, _num(usage, "output_tokens", "usage"),
                  _num(details, "thinking_tokens", "usage.output_tokens_details"))


def _rate_limit(ev: dict) -> dict:
    info = ev.get("rate_limit_info")
    wins = info.get("unifiedWindows") if isinstance(info, dict) else None
    if not isinstance(wins, dict) or not all(
            isinstance(wins.get(k), dict) and isinstance(wins[k].get("utilization"), (int, float))
            and isinstance(wins[k].get("resetsAt"), (int, float)) for k in ("five_hour", "seven_day")):
        raise UnexpectedOutput("rate_limit_event has no five_hour/seven_day windows")
    return info


@dataclass
class Parsed:
    text: str | None
    session_id: str | None
    tokens: Tokens
    rate_limit: dict | None
    error: str | None
    api_status: int | None


# Raises UnexpectedOutput when the stream is not what the CLI is known to print. A result with `is_error: true`
# is returned with `error` set (the CLI's message), tokens and the session id then being best effort.
def parse_stream(stdout: str) -> Parsed:
    evs = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            raise UnexpectedOutput(f"not JSON: {line[:100]!r}") from None
        if not isinstance(ev, dict) or not isinstance(ev.get("type"), str):
            raise UnexpectedOutput(f"not an event: {line[:100]!r}")
        evs.append(ev)
    results = [e for e in evs if e["type"] == "result"]
    if len(results) != 1:
        raise UnexpectedOutput(f"expected one result event, got {len(results)}")
    res = results[0]
    inits = [e for e in evs if e["type"] == "system" and e.get("subtype") == "init"]
    session_id = inits[0].get("session_id") if len(inits) == 1 else None
    limits = [e for e in evs if e["type"] == "rate_limit_event"]
    is_error, text = res.get("is_error"), res.get("result")
    if not isinstance(is_error, bool) or not isinstance(text, str):
        raise UnexpectedOutput("result has no is_error / result text")
    api_status = res.get("api_error_status")
    if is_error:
        try:
            tokens = _tokens(res.get("usage"))
        except UnexpectedOutput:
            tokens = Tokens()
        try:
            rl = _rate_limit(limits[-1]) if limits else None
        except UnexpectedOutput:
            rl = None
        return Parsed(None, session_id, tokens, rl, text, api_status if isinstance(api_status, int) and not isinstance(api_status, bool) else None)
    if not isinstance(session_id, str) or not session_id or len(inits) != 1:
        raise UnexpectedOutput("no system/init event with a session id")
    if res.get("session_id") not in (None, session_id):
        raise UnexpectedOutput("session ids of init and result differ")
    return Parsed(text, session_id, _tokens(res.get("usage")), _rate_limit(limits[-1]) if limits else None, None, None)


_LIMIT = re.compile(r"you['’]ve hit your\b[^\n]*?\blimit", re.I)
_RESET = re.compile(r"\bresets?\s+([^\n·]+)", re.I)
_NETWORK = re.compile(r"^API Error: 5\d\d\b|\boverloaded\b|\bECONN(?:REFUSED|RESET)\b|\bENOTFOUND\b|\bETIMEDOUT\b|"
                      r"\bfetch failed\b|\bUnable to connect\b|\btimed out\b", re.I)
_UNKNOWN_EFFORT = re.compile(r"unknown --effort value", re.I)


def classify_failure(message: str, api_status: int | None = None) -> Failure:
    if _LIMIT.search(message):
        m = _RESET.search(message)
        return Failure("usage_limit", message, m.group(1).strip().rstrip(".") if m else None)
    if (api_status is not None and not isinstance(api_status, bool) and api_status >= 500) or _NETWORK.search(message):
        return Failure("network", message)
    return Failure("other", message)


def read_limits(mode: str, timeout: float = 60) -> Limits | None:
    raise NotImplementedError("reading Claude limits is not implemented yet")


# Failures are returned in `Result.failure`, never retried: the caller decides.
def execute(inv: Invocation, timeout: float | None) -> Result:
    env = {k: v for k, v in os.environ.items() if k not in REMOVED_ENV}
    code, out, err, duration = run_process(inv.argv, inv.stdin, timeout, env)
    parsed, failure = None, None
    try:
        parsed = parse_stream(out)
    except UnexpectedOutput as e:
        if code != 0:
            failure = classify_failure(err or out[:300] or f"exit code {code}")
        else:
            failure = Failure("other", f"unexpected output: {e}")
    if parsed:
        error = classify_failure(parsed.error, parsed.api_status) if parsed.error is not None else None
        if error and error.kind == "usage_limit":  # a limit refusal must never be masked by the effort warning
            failure = error
        elif _UNKNOWN_EFFORT.search(err):
            failure = Failure("other", err.strip())
        elif error:
            failure = error
        elif code != 0:
            failure = Failure("other", f"exit code {code}: {err.strip()[:300]}")
    if not parsed:
        return Result(None, None, Tokens(), code, duration, failure, err)
    return Result(None if failure else parsed.text, parsed.session_id, parsed.tokens, code, duration, failure, err,
                  parsed.rate_limit)

