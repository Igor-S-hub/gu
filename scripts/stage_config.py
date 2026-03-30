"""StageConfig — описание одного этапа пайплайна перевода."""

from dataclasses import dataclass
from typing import Callable


@dataclass
class StageConfig:
    system_prompt: str
    model: str
    options: dict
    build_user_prompt: Callable[[int, int], str]
