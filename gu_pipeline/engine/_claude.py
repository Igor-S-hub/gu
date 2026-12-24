from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from ._proc import run_process
from .types import Failure, Invocation, LimitReadError, Limits, Result, Tokens, Window

# Observed on claude 2.1.352 (fixtures in tests/fixtures/claude). `claude -p --output-format stream-json --verbose`
# prints one JSON object per line: `system`/`init` (session_id, also with --no-session-persistence), `assistant`,
# `rate_limit_event` (rate_limit_info.unifiedWindows.five_hour / seven_day: utilization 0..1, resetsAt epoch s;
# normally one per call, but the docs only promise it on a status change) and `result` (result = the answer text,
# is_error, usage). `--bare` is not used: it ignores OAuth. `ANTHROPIC_MODEL` and `CLAUDE_CODE_EFFORT_LEVEL` override
# --model/--effort, so they are removed from the child environment. An unknown --effort value only prints a warning
# on stderr and the CLI runs at the default effort: that is turned into a failure here.
# The limit-hit text ("You've hit your session limit · resets 3pm") comes from the docs, not reproduced.
# Parsing is strict: any other shape is a failure of kind `other`, never a guessed answer. One exception: a
# `rate_limit_event` without the two windows only prints a warning and is ignored (limits then come from `/usage`).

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


def _unit(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1


def _rate_limit(ev: dict) -> dict:
    info = ev.get("rate_limit_info")
    wins = info.get("unifiedWindows") if isinstance(info, dict) else None
    if not isinstance(wins, dict) or not all(
            isinstance(wins.get(k), dict) and _unit(wins[k].get("utilization"))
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
    limits = []
    for e in evs:
        if e["type"] == "rate_limit_event":
            try:
                limits.append(_rate_limit(e))
            except UnexpectedOutput as w:
                print(f"warning: {w}: {json.dumps(e.get('rate_limit_info'))[:200]}", file=sys.stderr)
    is_error, text = res.get("is_error"), res.get("result")
    if not isinstance(is_error, bool) or not isinstance(text, str):
        raise UnexpectedOutput("result has no is_error / result text")
    api_status = res.get("api_error_status")
    if is_error:
        try:
            tokens = _tokens(res.get("usage"))
        except UnexpectedOutput:
            tokens = Tokens()
        return Parsed(None, session_id, tokens, limits[-1] if limits else None, text, api_status if isinstance(api_status, int) and not isinstance(api_status, bool) else None)
    if not isinstance(session_id, str) or not session_id or len(inits) != 1:
        raise UnexpectedOutput("no system/init event with a session id")
    if res.get("session_id") not in (None, session_id):
        raise UnexpectedOutput("session ids of init and result differ")
    return Parsed(text, session_id, _tokens(res.get("usage")), limits[-1] if limits else None, None, None)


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


# --- limits ---------------------------------------------------------------------------------------------------
# The module (one per process, hence one run of the tool) remembers the last known limits, the wall-clock time they
# were obtained, the wall-clock time of the last `/usage` attempt, whatever it returned, and why that attempt gave
# no value. One rule for every mode: a value younger than WAIT_REFRESH is served as is; an older one (or none) is
# refreshed through `/usage`, but not more often than once per WAIT_REFRESH, so an unknown answer is not retried on
# every nap. A failed refresh (unknown answer or `LimitReadError`) never discards the last known value: it is served
# however old, marked `stale` with the reason, and the caller judges it (a window whose reset time has passed counts
# as reset). Only when no value has ever been obtained does `LimitReadError` propagate, and None mean unknown. A
# `rate_limit_event` of a call replaces the value at once. A usage-limit refusal marks one window full (see
# `_mark_full`), since the refusal itself proves it. Ages are wall-clock (time.time keeps counting through a host
# sleep).
# `/usage` (no model call, cost 0): `usage_report` is a top-level field of its `assistant` event; `rate_limits` is
# null (seen on 2.1.352) or its `limits` is null when the CLI's request to the usage endpoint failed: unknown,
# which never replaces a known value. The human-readable text is never parsed (it may show stale numbers).
WAIT_REFRESH = 30 * 60.0
USAGE_ARGV = ["claude", "-p", "/usage", "--output-format", "stream-json", "--verbose", "--tools", "",
              "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence"]
_now = time.time


@dataclass
class _Known:
    limits: Limits | None = None      # last known limits
    obtained: float = 0.0             # wall-clock time of `limits`
    attempted: float | None = None    # wall-clock time of the last `/usage` attempt
    unknown: str | None = None        # why the last `/usage` attempt gave no value (None: it did, or none was made)


_known = _Known()


def forget_limits() -> None:
    global _known
    _known = _Known()


def _child_env() -> dict:
    return {k: v for k, v in os.environ.items() if k not in REMOVED_ENV}


def _from_event(info: dict) -> Limits:
    def window(k: str) -> Window:
        w = info["unifiedWindows"][k]
        return Window(round(w["utilization"] * 100, 6), float(w["resetsAt"]))
    return Limits(window("five_hour"), window("seven_day"))


def _usage_window(rows: list, kind: str) -> Window:
    found = [r for r in rows if isinstance(r, dict) and r.get("kind") == kind]
    if len(found) != 1:
        raise LimitReadError(f"/usage has {len(found)} rows of kind {kind!r}")
    pct, at = found[0].get("percent"), found[0].get("resets_at")
    if isinstance(pct, bool) or not isinstance(pct, (int, float)) or not 0 <= pct <= 100:
        raise LimitReadError(f"/usage {kind}.percent is not 0..100: {pct!r}")
    try:
        when = datetime.fromisoformat(at)
    except (TypeError, ValueError):
        raise LimitReadError(f"/usage {kind}.resets_at is not a date: {at!r}") from None
    if when.tzinfo is None:
        raise LimitReadError(f"/usage {kind}.resets_at has no time zone: {at!r}")
    return Window(float(pct), when.timestamp())


def parse_usage(stdout: str) -> Limits | str:
    """Limits, or the reason they are unknown."""
    reports = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            raise LimitReadError(f"/usage output is not JSON: {line[:100]!r}") from None
        if isinstance(ev, dict) and ev.get("type") == "result" and ev.get("is_error") is not False:
            raise LimitReadError(f"/usage result is an error: {str(ev.get('result'))[:200]}")
        if isinstance(ev, dict) and ev.get("type") == "assistant" and "usage_report" in ev:
            reports.append(ev["usage_report"])
    if len(reports) != 1 or not isinstance(reports[0], dict) or "rate_limits" not in reports[0]:
        raise LimitReadError("/usage has no usage_report.rate_limits")
    limits = reports[0]["rate_limits"]
    if limits is None:
        return "rate_limits null"
    if not isinstance(limits, dict) or "limits" not in limits:
        raise LimitReadError("/usage rate_limits has no limits")
    rows = limits["limits"]
    if rows is None:
        return "limits null"
    if not isinstance(rows, list):
        raise LimitReadError("/usage limits is not a list")
    return Limits(_usage_window(rows, "session"), _usage_window(rows, "weekly_all"))


def _ask_usage(timeout: float) -> Limits | str:
    try:
        ran = run_process(USAGE_ARGV, "", timeout, _child_env())
    except OSError as e:
        raise LimitReadError(f"cannot run claude /usage: {e}") from e
    if ran.timed_out:  # unknown
        return "timeout"
    if ran.code != 0:
        raise LimitReadError(f"claude /usage exited with {ran.code}: {(ran.err or ran.out).strip()[:300]}")
    return parse_usage(ran.out)


def read_limits(mode: str, timeout: float = 60) -> Limits | None:
    """`mode` is ignored: the rule is the same before a call and while waiting."""
    k, now = _known, _now()
    if k.limits is not None and now - k.obtained < WAIT_REFRESH:
        return k.limits
    if k.attempted is None or now - k.attempted >= WAIT_REFRESH:
        k.attempted = now
        try:
            got = _ask_usage(timeout)
        except LimitReadError as e:
            if k.limits is None:
                raise
            got = str(e)
        if isinstance(got, Limits):
            k.limits, k.obtained, k.unknown = got, now, None
        else:
            k.unknown = got
    if k.limits is not None and k.unknown:
        return replace(k.limits, stale=f"/usage: {k.unknown}")
    return k.limits


_SESSION = re.compile(r"\bsession\b", re.I)
_WEEK = re.compile(r"\bweek(?:ly)?\b", re.I)


# A usage-limit refusal proves a window is full, whatever the last numbers said. The window named in the refusal
# ("session" is the 5h one, "weekly" the week one) is set to 100% keeping its known reset time; with no window named,
# the fullest one that has not yet reset. Nothing is done when no limits are known or the chosen window has already
# reset (its reset time is past), so the gate just naps once after the refusal. The "resets 3pm" text is not parsed.
def _mark_full(message: str) -> None:
    k, now = _known, _now()
    if k.limits is None:
        return
    named = _LIMIT.search(message)
    named = named.group(0) if named else ""
    wins = {"primary": k.limits.primary, "secondary": k.limits.secondary}
    if _SESSION.search(named):
        pick = "primary"
    elif _WEEK.search(named):
        pick = "secondary"
    else:
        live = {n: w for n, w in wins.items() if w.resets_at > now}
        if not live:
            return
        pick = max(live, key=lambda n: live[n].used_percent)
    if wins[pick].resets_at <= now:
        return
    k.limits = replace(k.limits, **{pick: Window(100.0, wins[pick].resets_at)})
    k.obtained = now


# Failures are returned in `Result.failure`, never retried: the caller decides.
def execute(inv: Invocation, timeout: float | None) -> Result:
    code, out, err, duration, _ = run_process(inv.argv, inv.stdin, timeout, _child_env())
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
    if parsed and parsed.rate_limit:
        _known.limits, _known.obtained, _known.unknown = _from_event(parsed.rate_limit), _now(), None
    if failure and failure.kind == "usage_limit":
        _mark_full(failure.message)
    if not parsed:
        return Result(None, None, Tokens(), code, duration, failure, err)
    return Result(None if failure else parsed.text, parsed.session_id, parsed.tokens, code, duration, failure, err,
                  parsed.rate_limit)

