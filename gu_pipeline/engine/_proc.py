"""Subprocess call shared by the private engine modules: a timeout is reported as exit code -1, not raised."""
from __future__ import annotations

import subprocess
import time


def run_process(argv: list[str], stdin: str, timeout: float | None, env: dict | None = None
                ) -> tuple[int, str, str, float]:
    """Returns (exit code, stdout, stderr, duration in seconds)."""
    start = time.monotonic()
    kw = {} if env is None else {"env": env}
    try:
        proc = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout, **kw)
        code, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as e:
        code, out, err = -1, _text(e.stdout), f"timed out after {timeout}s"
    return code, out, err, time.monotonic() - start


def _text(x) -> str:
    return x.decode("utf-8", "replace") if isinstance(x, bytes) else (x or "")
