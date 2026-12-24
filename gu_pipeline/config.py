from __future__ import annotations

import tomllib
from dataclasses import MISSING, dataclass, fields
from pathlib import Path

from .engine import ENGINES

STEP_NAMES = frozenset({"translator", "chronicler", "plot_shrink", "pravka", "arbiter", "retropravka",
                        "note_reviewer"})
STEP_KEYS = ("engine", "model", "effort", "role_file")
TOP_KEYS = frozenset({"batch_hanzi", "style", "steps", "limit", "limit_week", "term_check", "plot_limit_tokens",
                      "arbiter_period", "note_review", "core_size", "common_word_chapters", "card", "arbiter"})


class ConfigError(Exception):
    pass


# Model and effort are opaque strings passed to the CLI as written; the tool has no effort policy of its own.
# Policy for the config author: if translation quality is poor, change the model, not the effort.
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
    source: Path | None = None  # the file this config was loaded from (the run re-reads its limits from it)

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


# Single source of the optional keys' defaults: the Config fields; the two opt-outs are on by default.
_DEFAULTS = {f.name: f.default for f in fields(Config) if f.default is not MISSING} | {"card": True, "arbiter": True}


def load_thresholds(path: Path | str) -> dict[str, float]:
    """Only `limit` and `limit_week` of the config file, validated as numbers: the run re-reads them while going."""
    path = Path(path)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ConfigError(f"cannot read config {path}: {e}") from e
    out = {}
    for name, key in (("5h", "limit"), ("week", "limit_week")):
        value = raw.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigError(f"config {path}: key {key!r} must be a number, got {value!r}")
        out[name] = float(value)
    return out


def load(path: Path | str = "pipeline.toml") -> Config:
    path = Path(path)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ConfigError(f"cannot read config {path}: {e}") from e
    base = path.parent
    unknown = sorted(set(raw) - TOP_KEYS)
    if unknown:
        raise ConfigError(f"config {path}: unknown key(s) {', '.join(map(repr, unknown))}")
    for key in ("batch_hanzi", "style", "limit", "limit_week", "steps"):
        if key not in raw:
            raise ConfigError(f"config {path}: missing key {key!r}")
    if not isinstance(raw["steps"], dict):
        raise ConfigError(f"config {path}: 'steps' must be a table")
    steps = {}
    for name, s in raw["steps"].items():
        if name not in STEP_NAMES:
            raise ConfigError(f"config {path}: unknown step {name!r} (one of {', '.join(sorted(STEP_NAMES))})")
        if not isinstance(s, dict):
            raise ConfigError(f"config {path}: step {name!r} must be a table")
        for key in STEP_KEYS:
            if key not in s:
                raise ConfigError(f"config {path}: step {name!r} is missing key {key!r}")
            if not isinstance(s[key], str) or not s[key].strip():
                raise ConfigError(f"config {path}: step {name!r} key {key!r} must be a non-empty string")
        extra = sorted(set(s) - set(STEP_KEYS))
        if extra:
            raise ConfigError(f"config {path}: step {name!r} has unknown key(s) {', '.join(map(repr, extra))}")
        if s["engine"] not in ENGINES:
            raise ConfigError(f"config {path}: step {name!r} has unknown engine {s['engine']!r} "
                              f"(one of {', '.join(ENGINES)})")
        role = base / s["role_file"]
        if not role.is_file():
            raise ConfigError(f"role file for step {name!r} not found: {role}")
        steps[name] = Step(s["engine"], s["model"], s["effort"], role)
    if not isinstance(raw["style"], str) or not raw["style"].strip():
        raise ConfigError(f"config {path}: key 'style' must be a non-empty string")
    style = base / raw["style"]
    if not style.is_file():
        raise ConfigError(f"style.md not found: {style}")

    def get(key, kind):
        value = raw[key] if key in raw else _DEFAULTS[key]
        if kind is bool:
            ok = isinstance(value, bool)
        elif kind is int:
            ok = isinstance(value, int) and not isinstance(value, bool)
        else:
            ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        if not ok:
            raise ConfigError(f"config {path}: key {key!r} must be {'a boolean' if kind is bool else 'a number'}"
                              f"{' (integer)' if kind is int else ''}, got {value!r}")
        return float(value) if kind is float else value

    batch_hanzi, limit, limit_week = get("batch_hanzi", int), get("limit", float), get("limit_week", float)
    term_check, note_review = get("term_check", bool), get("note_review", bool)
    card_on, arbiter_on = get("card", bool), get("arbiter", bool)
    if term_check and "pravka" not in steps:
        raise ConfigError(f"config {path}: term_check is on but [steps.pravka] is missing")
    for on, toggle, step_name, what in ((card_on, "card", "chronicler", "the карточка"),
                                        (arbiter_on, "arbiter", "arbiter", "the арбитр")):
        if not on:  # explicit opt-out: the step is dropped even when configured
            steps.pop(step_name, None)
        elif step_name not in steps:
            raise ConfigError(f"config {path}: [steps.{step_name}] is missing; {what} is mandatory "
                              f"(set `{toggle} = false` to switch it off)")
    if "chronicler" in steps and "plot_shrink" not in steps:
        raise ConfigError(f"config {path}: [steps.chronicler] is set but [steps.plot_shrink] is missing")
    if "arbiter" in steps and "retropravka" not in steps:
        raise ConfigError(f"config {path}: [steps.arbiter] is set but [steps.retropravka] is missing")
    period = get("arbiter_period", int)
    if period < 1:
        raise ConfigError(f"config {path}: arbiter_period must be positive")
    core_size = get("core_size", int)
    if core_size < 0:
        raise ConfigError(f"config {path}: core_size must not be negative")
    common_word_chapters = get("common_word_chapters", int)
    if common_word_chapters < 1:
        raise ConfigError(f"config {path}: common_word_chapters must be positive")
    return Config(batch_hanzi, style, steps, limit, limit_week, term_check, get("plot_limit_tokens", int), period,
                  note_review, core_size, common_word_chapters, path)
