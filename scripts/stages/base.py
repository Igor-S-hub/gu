"""Базовый класс для конфигурации этапа пайплайна перевода."""

from abc import ABC, abstractmethod

from paths import load_glossary


class StageConfig(ABC):
    def __init__(self) -> None:
        self.glossary: str = load_glossary()

    @property
    @abstractmethod
    def model(self) -> str: ...

    @property
    @abstractmethod
    def options(self) -> dict: ...

    @property
    @abstractmethod
    def system_prompt(self) -> str: ...

    @abstractmethod
    def build_user_prompt(self, volume: int, chapter: int) -> str: ...
