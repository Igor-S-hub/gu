from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Invocation:
    step: str
    model: str
    effort: str
    argv: list[str]
    stdin: str
    engine: str = "codex"
    role_file: Path | None = None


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
