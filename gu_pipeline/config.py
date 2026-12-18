from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

ENGINES = ("codex", "claude")
STEP_KEYS = ("engine", "model", "effort", "role_file")
TOP_KEYS = frozenset({"batch_hanzi", "style", "steps", "limit", "limit_week", "term_check", "plot_limit_tokens",
                      "arbiter_period", "note_review", "core_size", "common_word_chapters", "card", "arbiter"})


# Model and effort are opaque strings passed to the CLI as written; the tool has no effort policy of its own.
# Policy for the config author: if translation quality is poor, change the model, not the effort.
class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Step:
    engine: str
    model: str
    effort: str
    role_file: Path


@dataclass(frozen=True)
class Config:
    batch_hanzi: int
    style: Path
    steps: dict[str, Step]
    limit: float  # percent; the 5-hour window at or above it pauses the run
    limit_week: float  # percent; the weekly window at or above it pauses the run
    term_check: bool = True  # soft term check + правка; needs [steps.pravka]
    plot_limit_tokens: int = 1500  # карточка plot limit in estimated tokens
    arbiter_period: int = 50  # the арбитр runs at the first пачка boundary reaching each multiple
    note_review: bool = True  # switch for the рецензент примечаний (it also needs [steps.note_reviewer])
    core_size: int = 15  # entries in the ядро of a volume
    common_word_chapters: int = 5  # a new term in at least this many earlier оригинал chapters is queued as a common word

    @property
    def limit_thresholds(self) -> dict[str, float]:
        return {"5h": self.limit, "week": self.limit_week}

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
    unknown = sorted(set(raw) - TOP_KEYS)
    if unknown:
        raise ConfigError(f"config {path}: unknown key {unknown[0]!r}")
    try:
        steps = {}
        for name, s in raw["steps"].items():
            for key in STEP_KEYS:
                if key not in s:
                    raise ConfigError(f"config {path}: step {name!r} is missing key {key!r}")
            extra = sorted(set(s) - set(STEP_KEYS))
            if extra:
                raise ConfigError(f"config {path}: step {name!r} has unknown key {extra[0]!r}")
            if s["engine"] not in ENGINES:
                raise ConfigError(f"config {path}: step {name!r} has unknown engine {s['engine']!r} "
                                  f"(one of {', '.join(ENGINES)})")
            role = base / s["role_file"]
            if not role.is_file():
                raise ConfigError(f"role file for step {name!r} not found: {role}")
            steps[name] = Step(s["engine"], s["model"], s["effort"], role)
        style = base / raw["style"]
        batch_hanzi = int(raw["batch_hanzi"])
        limit, limit_week = float(raw["limit"]), float(raw["limit_week"])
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
    core_size = int(raw.get("core_size", 15))
    if core_size < 0:
        raise ConfigError(f"config {path}: core_size must not be negative")
    common_word_chapters = int(raw.get("common_word_chapters", 5))
    if common_word_chapters < 1:
        raise ConfigError(f"config {path}: common_word_chapters must be positive")
    return Config(batch_hanzi, style, steps, limit, limit_week, term_check,
                  int(raw.get("plot_limit_tokens", 1500)), period, bool(raw.get("note_review", True)), core_size,
                  common_word_chapters)
