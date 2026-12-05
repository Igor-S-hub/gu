"""Pipeline config: loaded from a TOML file in the repo (`pipeline.toml`).

    batch_hanzi = 3000
    limit_threshold = 80               # percent of either usage window, default 80
    term_check = true                  # soft term check + правка (default true; needs [steps.pravka])
    style = "style.md"                 # paths are relative to the config file
    plot_limit_tokens = 1500           # карточка plot limit, see card.estimate_tokens
    [steps.translator]
    model = "..."; effort = "medium"; role_file = "roles/translator.md"

    arbiter_period = 50                # арбитр/ретроправка every N глав (global number), default 50

Only the term check (`term_check`) and the рецензент примечаний (`note_review`) are plain toggles.
The карточка and the арбитр are mandatory: a missing `[steps.chronicler]` / `[steps.arbiter]` is a startup
error unless `card = false` / `arbiter = false` is set explicitly.
The арбитр needs `[steps.retropravka]` (the fix call). The рецензент примечаний is on when
`[steps.note_reviewer]` is present (and `note_review = false` is not set); it runs on the same period boundary
as the арбитр, after it (see notes.py).
The карточка needs `[steps.plot_shrink]` (the "shorten the plot to N" call) as well.

A missing role file or `style.md` is a startup error (ConfigError).
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

ALLOWED_EFFORTS = ("none", "minimal", "low", "medium")


def check_effort(effort: str) -> str:
    """Reject effort above medium: if quality is poor, change the model, not the effort."""
    if effort not in ALLOWED_EFFORTS:
        raise ValueError(
            f"effort {effort!r} is not allowed (max medium; one of {', '.join(ALLOWED_EFFORTS)})"
        )
    return effort


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Step:
    model: str
    effort: str
    role_file: Path


@dataclass(frozen=True)
class Config:
    batch_hanzi: int
    style: Path
    steps: dict[str, Step]
    limit_threshold: float = 80.0  # percent; a window at or above it pauses the run
    term_check: bool = True  # soft term check + правка; needs [steps.pravka]
    plot_limit_tokens: int = 1500  # карточка plot limit in estimated tokens
    arbiter_period: int = 50  # the арбитр runs at the first пачка boundary reaching each multiple
    note_review: bool = True  # switch for the рецензент примечаний (it also needs [steps.note_reviewer])

    @property
    def arbiter_enabled(self) -> bool:
        return "arbiter" in self.steps

    @property
    def notes_enabled(self) -> bool:
        return self.note_review and "note_reviewer" in self.steps

    @property
    def card_enabled(self) -> bool:
        return "chronicler" in self.steps


def load(path: Path | str = "pipeline.toml") -> Config:
    path = Path(path)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ConfigError(f"cannot read config {path}: {e}") from e
    base = path.parent
    try:
        steps = {}
        for name, s in raw["steps"].items():
            role = base / s["role_file"]
            if not role.is_file():
                raise ConfigError(f"role file for step {name!r} not found: {role}")
            steps[name] = Step(s["model"], check_effort(s["effort"]), role)
        style = base / raw["style"]
        batch_hanzi = int(raw["batch_hanzi"])
    except KeyError as e:
        raise ConfigError(f"config {path}: missing key {e}") from e
    if not style.is_file():
        raise ConfigError(f"style.md not found: {style}")
    term_check = bool(raw.get("term_check", True))
    if term_check and "pravka" not in steps:
        raise ConfigError(f"config {path}: term_check is on but [steps.pravka] is missing")
    for toggle, step_name, what in (("card", "chronicler", "the карточка"), ("arbiter", "arbiter", "the арбитр")):
        if not raw.get(toggle, True):  # explicit opt-out: the step is dropped even when configured
            steps.pop(step_name, None)
        elif step_name not in steps:
            raise ConfigError(f"config {path}: [steps.{step_name}] is missing; {what} is mandatory "
                              f"(set `{toggle} = false` to switch it off)")
    if "chronicler" in steps and "plot_shrink" not in steps:
        raise ConfigError(f"config {path}: [steps.chronicler] is set but [steps.plot_shrink] is missing")
    if "arbiter" in steps and "retropravka" not in steps:
        raise ConfigError(f"config {path}: [steps.arbiter] is set but [steps.retropravka] is missing")
    period = int(raw.get("arbiter_period", 50))
    if period < 1:
        raise ConfigError(f"config {path}: arbiter_period must be positive")
    return Config(batch_hanzi, style, steps, float(raw.get("limit_threshold", 80)), term_check,
                  int(raw.get("plot_limit_tokens", 1500)), period, bool(raw.get("note_review", True)))
