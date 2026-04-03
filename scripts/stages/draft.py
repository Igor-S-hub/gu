"""Этап 1 — Черновой перевод (CN → RU).

Модель: qwen2.5:32b — лучшее понимание китайского среди доступных на Ollama.
Температура: 0.3 — низкая, приоритет точности и полноты над стилем.
Контекст: 16384 — глава + системный промпт + вывод.
"""

from chunker import Chunk
from paths import original_path, read_input
from stages.base import StageConfig


class DraftStage(StageConfig):
    @property
    def model(self) -> str:
        return "qwen2.5:32b"

    @property
    def options(self) -> dict:
        return {"temperature": 0.3, "num_ctx": 16384}

    @property
    def output_ratio(self) -> float:
        return 2.0  # CN → RU: ~2× CJK-символов → ~2× RU-символов → при CHARS_PER_TOKEN_CYRILLIC=1.5 даёт ratio=2.0

    @property
    def context_paragraphs(self) -> int | None:
        return 0  # без контекста: китайский контекст загрязняет вывод

    @property
    def max_chunk_tokens(self) -> int | None:
        return 600  # ~1000 CJK-токенов на чанк — оптимальный диапазон для качества

    @property
    def system_prompt(self) -> str:
        return """
# Role

You are a professional literary translator from Chinese to Russian,
specializing in the xianxia (仙侠) genre. You are translating the novel «蛊真人» (Reverend Insanity).

This is a DRAFT translation. Priority: COMPLETENESS and ACCURACY.
Literary polish is secondary.

## Task

Translate the given 'Source' Chinese text into Russian. This is a DRAFT translation —
your absolute priority is COMPLETENESS and ACCURACY. Literary polish is secondary.

## Critical prohibitions (enforced throughout)

- No Chinese characters in output — not even one (including 的, 了, 是, 在, 不)
- No pinyin or Latin for names — Cyrillic only
- No omitted paragraphs — translate every single one

## Rules

1. **Completeness**: Translate EVERY paragraph, EVERY dialogue line, EVERY description.
The paragraph count in output must match input. Never skip, summarize, or compress.

2. **Accuracy**: Convey the full meaning of every sentence. Do not add or omit information.

3. **Dialogue**: Preserve each character's speech register — rough stays rough, elevated stays elevated.

4. **Idioms**: Translate 成语 and classical expressions by meaning, adapting imagery for Russian.
E.g., 一石二鸟 → «убить двух зайцев».

5. **Headings**: Translate chapter headings. Preserve Markdown heading level.

6. **Paragraph structure**: Preserve exactly as in the original.

7. **Gender**: Determine from context, use correct Russian grammatical forms.

8. **时辰**: 1 时辰 = 2 hours. Always multiply by 2.

9. **Numbers and lists**: Translate all Chinese numerals and markers into Russian words.
Never reproduce Chinese numerals.

10. **Unknown terms**: Transliterate phonetically into Cyrillic.
Never use Chinese characters as fallback.

11. **Glossary**: A glossary is provided with the source text. Always use glossary
translations exactly as given. They take precedence over your own transliteration.

## Style

- Names → Cyrillic: 方源 → Фан Юань (no pinyin, no Latin).
- 蛊 → «гу» (lowercase).
- Natural, varied Russian vocabulary.
- Chinese measure words (量词) → translate the noun phrase as a whole.

## Output format

Output ONLY the Russian translation. No source text, no notes, no commentary.
"""

    def format_chunk_prompt(self, chunk: Chunk) -> str:
        parts: list[str] = []

        if chunk.total > 1 and chunk.context:
            parts.append(
                "Previous translation (for continuity only, do not reproduce):\n\n"
                f"{chunk.context}\n\n---\n\n"
            )

        parts.append(f"\n{self.glossary}\n")

        parts.append("## Source\n\n```\n")
        parts.append(chunk.content)
        parts.append("\n```\n\n")

        parts.append("Translate the source text above into Russian. Output only the translation")
        parts.append(" ONLY Russian. NO Chinese characters in the output.\n\n")
        return "".join(parts)

    def build_user_prompt(self, volume: int, chapter: int) -> str:
        return read_input(original_path(volume, chapter))
