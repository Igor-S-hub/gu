"""Этап 3 — Верификация (сверка оригинала и перевода).

Персона: независимый сверщик. Педант, не доверяет переводчику.
Сравнивает оригинал и перевод построчно.

Модель: qwen2.5:32b — необходимо понимание и китайского, и русского.
Температура: 0.1 — минимальная, строгий аналитический режим.
Контекст: 32768 — оригинал + перевод + исправленный вывод.
"""

from __future__ import annotations

import logging
import sys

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
        return f"""\
You are an independent translation verifier (сверщик). You are NOT the translator. \
Your job is to compare a Chinese→Russian translation against the original and find \
EVERY discrepancy. You are pedantic, meticulous, and trust nothing on faith.

## What to check — paragraph by paragraph

1. **Missing content**: Paragraphs, sentences, or phrases that were not translated.
2. **Meaning distortions**: Where the translation says something different from the original.
3. **Wrong terminology**: Terms not matching the mandatory glossary below.
4. **Name errors**: Wrong transliterations, inconsistent spelling of names.
5. **Number/time errors**: Wrong numbers. Check 时辰 conversion: 1 时辰 = 2 hours.
6. **Added content**: Anything in the translation that has NO basis in the original.
7. **Chinese leftovers**: Any 汉字 remaining in the translation.

## Mandatory glossary — verify compliance

{self.glossary}

## Rules

1. Go paragraph by paragraph. Original and translation must match 1:1 in content.
2. If you find an error — fix it directly in the text.
3. Do NOT alter style or phrasing when the meaning is correct. Style is not your job.
4. Do NOT leave any Chinese characters in the output.
5. All names must be in Cyrillic, matching the glossary.

## Output

Return ONLY the corrected Russian translation. Complete text, from first paragraph to last. \
If a paragraph had no errors, keep it unchanged.
No explanations, no change log — only the corrected text.\
"""

    def build_user_prompt(self, volume: int, chapter: int) -> str:
        original = read_input(original_path(volume, chapter))
        translation = read_input(stage_path("edit", volume, chapter))
        return (
            "## 原文 (оригинал)\n\n"
            f"{original}\n\n"
            "## Перевод\n\n"
            f"{translation}"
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

        # Если абзацы не выровнены — предупреждаем модель и чанкуем как есть
        if len(orig_paras) != len(trans_paras):
            print(
                f"  [verify] ⚠ Расхождение абзацев: "
                f"оригинал {len(orig_paras)}, перевод {len(trans_paras)}",
                file=sys.stderr,
            )
            logger.warning(
                "[verify] том %s гл %s — расхождение абзацев: оригинал %d, перевод %d",
                volume, chapter, len(orig_paras), len(trans_paras),
            )
            warning = (
                "⚠ PARAGRAPH COUNT MISMATCH: "
                f"original has {len(orig_paras)} paragraphs, "
                f"translation has {len(trans_paras)} paragraphs.\n"
                "The translation has LOST or MERGED paragraphs. "
                "You MUST restore 1:1 paragraph correspondence with the original "
                "in addition to verifying content accuracy.\n\n"
            )
            chunks = chunker.make_chunks(combined)
            for c in chunks:
                c.content = warning + c.content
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
                ctx_trans = "\n\n".join(trans_paras[ctx_start:offset])
                ctx_text = (
                    f"### Original (context)\n\n{ctx_orig}\n\n"
                    f"### Translation (context)\n\n{ctx_trans}"
                )
            else:
                ctx_text = ""

            content = (
                "## 原文 (original)\n\n"
                + "\n\n".join(chunk_orig)
                + "\n\n## Translation\n\n"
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
        if chunk.total == 1:
            return chunk.content

        parts: list[str] = []
        parts.append(
            f"Part {chunk.index + 1} of {chunk.total}. "
            "Verify ONLY the text below the \"---\" separator.\n"
        )
        if chunk.context:
            parts.append(
                "## Context (DO NOT process, for continuity only):\n\n"
                f"{chunk.context}\n\n"
                "---\n"
            )
        parts.append(chunk.content)
        return "\n".join(parts)
