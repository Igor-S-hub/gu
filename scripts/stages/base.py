"""Базовый класс для конфигурации этапа пайплайна перевода."""

from __future__ import annotations

from abc import ABC, abstractmethod

from chunker import Chunk, ChunkedRequest, TextChunker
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

    @property
    def num_predict(self) -> int:
        """Лимит токенов вывода для Ollama num_predict.

        Зависит только от конфига этапа — не требует экземпляра TextChunker.
        """
        return int(self.max_chunk_tokens * self.output_ratio * TextChunker.NUM_PREDICT_MARGIN)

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

    def make_request(self, volume: int, chapter: int) -> ChunkedRequest:
        """Создать итерируемый LLM-запрос для главы."""
        chunker = TextChunker(
            num_ctx=self.options.get("num_ctx", 16384),
            system_prompt=self.system_prompt,
            output_ratio=self.output_ratio,
            context_paragraphs=self.context_paragraphs,
            max_chunk_tokens=self.max_chunk_tokens,
        )
        chunks = self.make_chunks(volume, chapter, chunker)
        return ChunkedRequest(chunks, self.format_chunk_prompt)

    def format_chunk_prompt(self, chunk: Chunk) -> str:
        """Сформировать user prompt из чанка.

        Всегда оборачивает content инструкцией с напоминанием о языке вывода.
        Для multi-chunk добавляет номер части и контекст.
        """
        parts: list[str] = []

        # Языковой запрет идёт первым — до Part N и до исходника.
        # Это снижает вероятность "эха" (модель цитирует исходник перед переводом).
        parts.append("Output ONLY Russian. No Chinese characters in the output — not even one.\n\n")

        if chunk.total > 1:
            parts.append(f"Part {chunk.index + 1} of {chunk.total}.\n\n")
            if chunk.context:
                parts.append(
                    "<context>\n"
                    "Preceding translation — for continuity only. "
                    "DO NOT reproduce or quote the source Chinese text.\n\n"
                    f"{chunk.context}\n"
                    "</context>\n\n"
                )

        parts.append("Translate the text in <source> tags into Russian:\n\n<source>\n")
        parts.append(chunk.content)
        parts.append("\n</source>")
        return "".join(parts)
