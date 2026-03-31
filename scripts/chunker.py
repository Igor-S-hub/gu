"""Разбивка текста на чанки для работы в пределах контекстного окна LLM.

Класс TextChunker:
  - оценивает количество токенов в смешанном CJK/Кириллица/Латиница тексте
  - динамически вычисляет размер чанка с учётом системного промпта, контекста и вывода
  - разбивает текст строго по границам абзацев
  - добавляет контекстные абзацы из предыдущего чанка для сохранения связности
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass


@dataclass
class Chunk:
    """Выровненный по абзацам сегмент текста с контекстом из предыдущего чанка."""

    content: str    # Абзацы для обработки
    context: str    # Предыдущие абзацы для связности (не обрабатываются)
    index: int      # Номер чанка (с 0)
    total: int      # Общее количество чанков


class TextChunker:
    """Разбивает текст на чанки, выровненные по абзацам.

    Размер чанка вычисляется динамически:
      num_ctx — контекстное окно модели
      system_prompt — фиксированные токены системного промпта
      output_ratio — ожидаемое соотношение выход/вход
      SAFETY_MARGIN — запас на служебные токены и погрешность оценки
      context_paragraphs — абзацы из предыдущего чанка для связности

    Бюджет на контент чанка:
      usable = num_ctx × (1 − SAFETY_MARGIN)
      content_budget = (usable − system_tokens − context_tokens) / (1 + output_ratio)
    """

    # ── Конфигурируемые константы ────────────────────────────────────────────
    CONTEXT_PARAGRAPHS = 3           # Абзацев контекста из предыдущего чанка
    SAFETY_MARGIN = 0.15             # Запас на погрешность оценки токенов (~15 %)
    DEFAULT_OUTPUT_RATIO = 1.5       # Ожидаемое соотношение выход/вход
    NUM_PREDICT_MARGIN = 1.2         # Запас +20 % для num_predict
    CHARS_PER_TOKEN_CJK = 1.5       # ≈ 1.5 символа на токен для CJK
    CHARS_PER_TOKEN_CYRILLIC = 1.5  # ≈ 1.5 символа на токен для кириллицы (qwen2.5)
    CHARS_PER_TOKEN_LATIN = 4.0     # ≈ 4 символа на токен для латиницы

    def __init__(
        self,
        num_ctx: int,
        system_prompt: str,
        *,
        output_ratio: float | None = None,
        context_paragraphs: int | None = None,
        max_chunk_tokens: int | None = None,
    ) -> None:
        self.num_ctx = num_ctx
        self.output_ratio = (
            output_ratio if output_ratio is not None else self.DEFAULT_OUTPUT_RATIO
        )
        self.context_paragraphs = (
            context_paragraphs if context_paragraphs is not None
            else self.CONTEXT_PARAGRAPHS
        )
        self.max_chunk_tokens = max_chunk_tokens
        self._system_tokens = self.estimate_tokens(system_prompt)

    # ── Оценка токенов ───────────────────────────────────────────────────────

    def estimate_tokens(self, text: str) -> int:
        """Эвристическая оценка токенов для смешанного CJK/Кириллица/Латиница текста.

        Каждый символ классифицируется по Unicode-блоку, затем применяется
        соответствующий коэффициент символов-на-токен.
        """
        if not text:
            return 0
        cjk = cyrillic = other = 0
        for ch in text:
            cp = ord(ch)
            if (
                0x4E00 <= cp <= 0x9FFF        # CJK Unified Ideographs
                or 0x3400 <= cp <= 0x4DBF     # CJK Extension A
                or 0x3000 <= cp <= 0x303F     # CJK Symbols and Punctuation
                or 0xFF00 <= cp <= 0xFFEF     # Fullwidth Forms
                or 0x2E80 <= cp <= 0x2EFF     # CJK Radicals Supplement
            ):
                cjk += 1
            elif 0x0400 <= cp <= 0x04FF:      # Cyrillic
                cyrillic += 1
            else:
                other += 1
        tokens = (
            cjk / self.CHARS_PER_TOKEN_CJK
            + cyrillic / self.CHARS_PER_TOKEN_CYRILLIC
            + other / self.CHARS_PER_TOKEN_LATIN
        )
        return max(int(tokens), 1)

    @property
    def num_predict(self) -> int:
        """Лимит токенов вывода для Ollama num_predict.

        Вычисляется как max_chunk_tokens × output_ratio × NUM_PREDICT_MARGIN.
        Гарантирует, что модель остановится не позже ожидаемого вывода + запас.
        """
        return int(self.max_chunk_tokens * self.output_ratio * self.NUM_PREDICT_MARGIN)

    # ── Разбивка на абзацы ───────────────────────────────────────────────────

    @staticmethod
    def split_paragraphs(text: str) -> list[str]:
        """Разбить текст на абзацы по пустым строкам."""
        return [block.strip() for block in text.split("\n\n") if block.strip()]

    # ── Бюджет токенов ───────────────────────────────────────────────────────

    def content_budget(self, context_tokens: int = 0) -> int:
        """Максимум токенов контента при заданном объёме контекста.

        Формула: (usable − system − context) / (1 + output_ratio)
        Если задан max_chunk_tokens — применяется как дополнительный верхний предел
        (контроль размера чанка для качества, независимо от объёма контекстного окна).
        """
        usable = int(self.num_ctx * (1 - self.SAFETY_MARGIN))
        remaining = usable - self._system_tokens - context_tokens
        budget = max(int(remaining / (1 + self.output_ratio)), 0)
        if self.max_chunk_tokens is not None:
            budget = min(budget, self.max_chunk_tokens)
        return budget

    @staticmethod
    def _distribute_evenly(
        item_tokens: list[int], num_groups: int,
    ) -> list[int]:
        """Distribute items into *num_groups* groups of roughly equal total tokens.

        Returns a list of group sizes (number of items per group).
        Each step recalculates the target from remaining items so that
        earlier overweight groups are compensated by later ones.
        """
        n = len(item_tokens)
        if num_groups >= n:
            return [1] * n

        groups: list[int] = []
        i = 0

        for remaining_groups in range(num_groups, 0, -1):
            remaining_tokens = sum(item_tokens[i:])
            target = remaining_tokens / remaining_groups

            count = 0
            used = 0
            while i < n:
                pt = item_tokens[i]
                if count > 0:
                    overshoot = abs(used + pt - target)
                    undershoot = abs(used - target)
                    if overshoot >= undershoot:
                        break
                used += pt
                count += 1
                i += 1

            groups.append(max(count, 1))

        # Safety: remaining items go to the last group
        if i < n:
            groups[-1] += n - i

        return [g for g in groups if g > 0]

    def make_chunks(self, text: str) -> list[Chunk]:
        """Разбить текст на чанки по границам абзацев.

        Если текст помещается в одном запросе — возвращает один чанк
        без контекста. Иначе равномерно распределяет абзацы по чанкам
        и добавляет контекстные абзацы из предыдущего чанка.
        """
        paragraphs = self.split_paragraphs(text)
        if not paragraphs:
            return [Chunk(content="", context="", index=0, total=1)]

        para_tokens = [self.estimate_tokens(p) for p in paragraphs]
        total_tokens = sum(para_tokens)

        # Быстрый путь: помещается в один запрос
        if total_tokens <= self.content_budget():
            return [Chunk(content=text.strip(), context="", index=0, total=1)]

        # Определяем количество чанков по консервативному бюджету (с контекстом)
        avg_para = total_tokens / len(paragraphs)
        est_ctx = int(avg_para * min(self.context_paragraphs, len(paragraphs)))
        budget = self.content_budget(est_ctx)
        if budget <= 0:
            budget = self.content_budget()
        num_chunks = max(2, -(-total_tokens // budget))  # ceil division

        # Равномерно распределяем абзацы
        group_sizes = self._distribute_evenly(para_tokens, num_chunks)

        # Собираем Chunk-объекты
        chunks: list[Chunk] = []
        offset = 0
        for size in group_sizes:
            group_paras = paragraphs[offset : offset + size]

            if offset > 0 and self.context_paragraphs > 0:
                ctx_start = max(0, offset - self.context_paragraphs)
                ctx_text = "\n\n".join(paragraphs[ctx_start:offset])
            else:
                ctx_text = ""

            chunks.append(Chunk(
                content="\n\n".join(group_paras),
                context=ctx_text,
                index=len(chunks),
                total=0,
            ))
            offset += size

        for c in chunks:
            c.total = len(chunks)
        return chunks


class ChunkedRequest:
    """Итерируемый LLM-запрос: инкапсулирует чанки и форматирование промптов.

    current() возвращает форматированный user-prompt для текущего чанка
    без продвижения — позволяет повторить запрос при ошибке (retry).
    __next__() продвигает к следующему чанку и возвращает self.

    Использование:
        request = ChunkedRequest(chunks, formatter)
        for req in request:
            result = llm(req.current())               # нормальный запрос
            result = llm(retry_prefix + req.current()) # retry
    """

    def __init__(
        self,
        chunks: list[Chunk],
        formatter: Callable[[Chunk], str],
    ) -> None:
        self._chunks = chunks
        self._formatter = formatter
        self._index: int = -1

    def __len__(self) -> int:
        return len(self._chunks)

    def __iter__(self) -> Iterator[ChunkedRequest]:
        return self

    def __next__(self) -> ChunkedRequest:
        self._index += 1
        if self._index >= len(self._chunks):
            raise StopIteration
        return self

    @property
    def index(self) -> int:
        return self._index

    @property
    def total(self) -> int:
        return len(self._chunks)

    def current(self) -> str:
        """Форматированный user-prompt для текущего чанка."""
        return self._formatter(self._chunks[self._index])
