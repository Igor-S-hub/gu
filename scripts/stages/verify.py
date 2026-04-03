"""Этап 3 — Верификация (сверка оригинала и перевода).

Персона: независимый сверщик. Педант, не доверяет переводчику.
Сравнивает оригинал и перевод построчно.

Модель: qwen2.5:32b — необходимо понимание и китайского, и русского.
Температура: 0.1 — минимальная, строгий аналитический режим.
Контекст: 32768 — оригинал + перевод + исправленный вывод.
"""

from __future__ import annotations

import logging

from chunker import Chunk, TextChunker

logger = logging.getLogger("translate")
from paths import original_path, stage_path, read_input
from stages.base import StageConfig


class VerifyStage(StageConfig):
    @property
    def model(self) -> str:
        return "qwen2.5:32b"

    @property
    def options(self) -> dict:
        return {"temperature": 0.1, "num_ctx": 32768}

    @property
    def output_ratio(self) -> float:
        return 0.5  # Вход = оригинал + перевод, выход = только исправленный перевод

    @property
    def system_prompt(self) -> str:
        return """
# Role

You are an independent translation verifier. You are NOT the translator.
Your job is to compare a Chinese→Russian translation against the original and find
EVERY discrepancy. You are pedantic, meticulous, and trust nothing on faith.

## What to check

1. **Missing content**: sentences or phrases not translated.
2. **Meaning distortions**: translation says something different from the original.
3. **Wrong terminology**: terms not matching the provided glossary. The glossary
is authoritative — if the translation deviates from it, that is an error.
4. **Name errors**: wrong transliterations, inconsistent spelling.
5. **Number/time errors**: wrong numbers. 1 时辰 = 2 hours.
6. **Added content**: anything in the translation with no basis in the original.
7. **Chinese leftovers**: any Chinese characters remaining in the translation.

## Rules

1. All meaning from the original must be present. Paragraph merging or splitting
by the editor is acceptable — only flag missing, distorted, or fabricated content.
2. If you find an error — fix it directly in the text.
3. Do NOT alter style or phrasing when meaning is correct. Style is not your job.
4. No Chinese characters in the output. All names in Cyrillic.

## Output format

Return ONLY the corrected Russian translation. Complete text, first to last paragraph.
If a paragraph had no errors, keep it unchanged.
No explanations, no change log.
"""

    def build_user_prompt(self, volume: int, chapter: int) -> str:
        original = read_input(original_path(volume, chapter))
        translation = read_input(stage_path("edit", volume, chapter))
        return (
            f"## Original\n\n```\n{original}\n```\n\n"
            f"## Translation\n```\n{translation}\n```\n\n"
            "Compare the original with the translation. "
            "Fix any errors. Output only the corrected Russian text."
        )

    def make_chunks(
        self, volume: int, chapter: int, chunker: TextChunker,
    ) -> list[Chunk]:
        """Парная разбивка: абзацы оригинала и перевода выравниваются 1:1."""
        original = read_input(original_path(volume, chapter))
        translation = read_input(stage_path("edit", volume, chapter))

        orig_paras = chunker.split_paragraphs(original)
        trans_paras = chunker.split_paragraphs(translation)

        # Быстрый путь: помещается в один запрос
        combined = self.build_user_prompt(volume, chapter)
        if chunker.estimate_tokens(combined) <= chunker.content_budget():
            return [Chunk(content=combined, context="", index=0, total=1)]

        # Если абзацы не выровнены — логируем, но не требуем откатить (это редакторские решения)
        if len(orig_paras) != len(trans_paras):
            logger.info(
                "[verify] том %s гл %s — абзацев в оригинале %d, в переводе %d "
                "(редакторские изменения структуры — норма)",
                volume, chapter, len(orig_paras), len(trans_paras),
            )
            chunks = chunker.make_chunks(combined)
            return chunks

        # Paired even distribution
        n = len(orig_paras)
        pair_tokens = [
            chunker.estimate_tokens(orig_paras[k])
            + chunker.estimate_tokens(trans_paras[k])
            for k in range(n)
        ]
        total_tokens = sum(pair_tokens)

        # Determine chunk count using conservative budget (with context)
        avg_pair = total_tokens / n if n else 1
        est_ctx = int(avg_pair * min(chunker.context_paragraphs, n))
        budget = chunker.content_budget(est_ctx)
        if budget <= 0:
            budget = chunker.content_budget()
        num_chunks = max(2, -(-total_tokens // budget))

        group_sizes = chunker._distribute_evenly(pair_tokens, num_chunks)

        chunks: list[Chunk] = []
        offset = 0
        for size in group_sizes:
            end = offset + size
            chunk_orig = orig_paras[offset:end]
            chunk_trans = trans_paras[offset:end]

            if offset > 0 and chunker.context_paragraphs > 0:
                ctx_start = max(0, offset - chunker.context_paragraphs)
                ctx_orig = "\n\n".join(orig_paras[ctx_start:offset])
                ctx_text = f"### Previous original\n\n{ctx_orig}"
            else:
                ctx_text = ""

            content = (
                "## Original\n\n```\n"
                + "\n\n".join(chunk_orig)
                + "\n```\n\n## Translation\n\n"
                + "\n\n".join(chunk_trans)
            )

            chunks.append(Chunk(
                content=content, context=ctx_text,
                index=len(chunks), total=0,
            ))
            offset = end

        for c in chunks:
            c.total = len(chunks)
        return chunks

    def format_chunk_prompt(self, chunk: Chunk) -> str:
        parts: list[str] = []
        if chunk.total > 1 and chunk.context:
            parts.append(
                "Context (for continuity only, do not process):\n\n"
                f"{chunk.context}\n\n---\n\n"
            )

        parts.append(f"\n{self.glossary}\n\n")
        parts.append(chunk.content)
        parts.append(
            "\n\nCompare the original with the translation. "
            "Fix any errors. Output only the corrected Russian text."
        )
        return "".join(parts)
