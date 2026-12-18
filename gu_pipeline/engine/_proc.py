"""Subprocess call shared by the private engine modules: a timeout is reported (exit code -1, `timed_out`), not raised."""
from __future__ import annotations

import subprocess
import time
from typing import NamedTuple


class Ran(NamedTuple):
    code: int
    out: str
    err: str
    duration: float  # seconds
    timed_out: bool = False


def run_process(argv: list[str], stdin: str, timeout: float | None, env: dict | None = None
                ) -> Ran:
    start, timed_out = time.monotonic(), False
    kw = {} if env is None else {"env": env}
    try:
        proc = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout, **kw)
        code, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as e:
        code, out, err, timed_out = -1, _text(e.stdout), f"timed out after {timeout}s", True
    return Ran(code, out, err, time.monotonic() - start, timed_out)


def _text(x) -> str:
    return x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "")
