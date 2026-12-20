from __future__ import annotations

import shlex
from pathlib import Path

from . import _claude, _codex
from .types import BEFORE_CALL, WAITING, Invocation, Limits, Result
from .store import input_hash, save_answer
from .usage import append_usage

DEFAULT_TIMEOUT = 3600  # seconds; a hung call counts as a network failure

# Dispatch by движок: the only place that knows the private modules.
_MODULES = {"codex": _codex, "claude": _claude}
ENGINES = tuple(_MODULES)


def _module(engine: str):
    try:
        return _MODULES[engine]
    except KeyError:
        raise ValueError(f"unknown engine {engine!r}") from None


def build_invocation(step: str, role_file: Path, model: str, effort: str, message: str,
                     cwd: Path | str = ".", *, engine: str) -> Invocation:
    argv = _module(engine).build_argv(role_file, model, effort, cwd)
    return Invocation(step, model, effort, argv, message, engine, Path(role_file))


# `read_limits` returns `Limits`, or None when the engine has never reported its limits (the gate then tries the call; its answer carries the limits).
# `Limits.stale` is set when the values are the last known ones after a failed refresh; the caller judges their age.
# A malformed payload raises `LimitReadError`.
def read_limits(engine: str, mode: str, timeout: float = 60) -> Limits | None:
    if mode not in (BEFORE_CALL, WAITING):
        raise ValueError(f"unknown limit read mode {mode!r}")
    return _module(engine).read_limits(mode, timeout)


# Failures are returned in `Result.failure`, never retried: the caller decides.
def run(inv: Invocation, usage_path: Path | str = "usage.jsonl", dry_run: bool = False,
        extra: dict | None = None, timeout: float | None = DEFAULT_TIMEOUT) -> Result | None:
    if dry_run:
        print(shlex.join(inv.argv) + "  <<< " + repr(inv.stdin[:80]))
        return None
    h = input_hash(inv)  # before the call: the role file may change while it runs; unreadable is an error
    res = _module(inv.engine).execute(inv, timeout)
    # Only a successful real call enters the replay store; the usage line of a paid call is written first.
    stored = not res.failure and res.session_id and isinstance(res.text, str)
    append_usage(Path(usage_path), inv, res, extra, h if stored else None)
    if stored:
        save_answer(usage_path, res.session_id, res.text)
    return res
