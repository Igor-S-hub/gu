"""Базовый класс для конфигурации этапа пайплайна перевода."""

from __future__ import annotations

from abc import ABC, abstractmethod

from chunker import Chunk, TextChunker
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

    @property
    def output_ratio(self) -> float:
        """Ожидаемое соотношение выход/вход для расчёта бюджета чанков.

        По умолчанию 1.0 (RU → RU). Переопределить в этапах
        с другим соотношением (напр. draft: CN → RU ≈ 2.0).
        """
        return 1.0

    @property
    def context_paragraphs(self) -> int | None:
        """Абзацев контекста из предыдущего чанка (None = default TextChunker = 3)."""
        return None

    @property
    def max_chunk_tokens(self) -> int:
        """Жёсткий лимит токенов контента чанка для контроля качества.

        Определяется в каждом этапе исходя из модели и задачи.
        Правило: чем ближе к 1000 — тем лучше фокус модели, но больше чанков.
        """
        return 2000

    @abstractmethod
    def build_user_prompt(self, volume: int, chapter: int) -> str: ...

    def load_input(self, volume: int, chapter: int) -> str:
        """Загрузить исходный текст для разбивки на чанки.

        По умолчанию совпадает с build_user_prompt. Переопределить,
        если загрузка входных данных отличается от формирования промпта
        (напр. verify — два текста).
        """
        return self.build_user_prompt(volume, chapter)

    def make_chunks(
        self, volume: int, chapter: int, chunker: TextChunker,
    ) -> list[Chunk]:
        """Разбить вход на чанки. Переопределить для этапов с несколькими входами."""
        text = self.load_input(volume, chapter)
        return chunker.make_chunks(text)

    def format_chunk_prompt(self, chunk: Chunk) -> str:
        """Сформировать user prompt из чанка.

        Один чанк — возвращает content как есть (обратная совместимость).
        Несколько чанков — оборачивает content контекстом и инструкциями.
        """
        if chunk.total == 1:
            return chunk.content

        parts: list[str] = []
        parts.append(f"Part {chunk.index + 1} of {chunk.total}.\n")
        if chunk.context:
            parts.append(
                "<context>\n"
                "Preceding text — for continuity only. "
                "DO NOT translate, reproduce, or reference it in your output.\n\n"
                f"{chunk.context}\n"
                "</context>\n\n"
                "Process ONLY the following text:\n"
            )
        else:
            parts.append("Process the following text:\n")
        parts.append(chunk.content)
        return "\n".join(parts)
