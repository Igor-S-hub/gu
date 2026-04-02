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
        return 1000  # ~1000 CJK-токенов на чанк — оптимальный диапазон для качества

    @property
    def system_prompt(self) -> str:
        return f"""\
You are a professional literary translator from Chinese to Russian, \
specializing in the xianxia (仙侠) genre. You are translating the novel \
«蛊真人» (Reverend Insanity / Gu Zhen Ren).

## Task

Translate the given Chinese text into Russian. This is a DRAFT translation — \
your absolute priority is COMPLETENESS and ACCURACY. Literary polish is secondary.

## Critical prohibitions (enforced throughout)

- No Chinese characters in output — not even one (including 的, 了, 是, 在, 不)
- No pinyin or Latin for names — Cyrillic only
- No omitted paragraphs — translate every single one

## Rules

1. **COMPLETENESS — CRITICAL**: Translate EVERY paragraph, EVERY dialogue line, \
EVERY description. The number of paragraphs in your output must equal the number \
in the input. NEVER skip, summarize, or compress any part.

2. **Accuracy**: Convey the full meaning of every sentence. Do not add information \
not present in the original. Do not omit details even if they seem repetitive.

3. **Dialogue**: Preserve each character's speech patterns. Rough speech stays rough, \
elevated speech stays elevated.

4. **Poetry and idioms**: Translate 成语 and classical expressions by meaning, not literally. \
Adapt imagery for the Russian reader while preserving the spirit. \
E.g., 一石二鸟 → «убить двух зайцев одним выстрелом» (not «одним камнем двух птиц»).

5. **Chapter heading**: Translate it. Preserve its Markdown heading level (e.g., # → #).

6. **Paragraph structure**: Preserve exactly as in the original.

7. **Gender**: Chinese often omits gender markers. Determine gender from context and use \
correct Russian grammatical forms (pronouns, adjective/verb endings).

8. **时辰 (shíchén)**: 1 时辰 = 2 modern hours. ALWAYS multiply by 2. \
一个时辰 → два часа, 三个时辰 → шесть часов, 半个时辰 → один час.

9. **Enumeration markers and counting**: Translate all Chinese list markers and counting \
numerals into Russian. Examples: 一、二、三 → первый, второй, третий; \
第一步、第二步 → шаг первый, шаг второй; \
二十四、二十五、二十六……二十七 → «двадцать четыре, двадцать пять, двадцать шесть… двадцать семь». \
NEVER reproduce Chinese numerals or markers — not even in parentheses.

10. **Unknown terms**: If a name, Gu, or concept is absent from the glossary, \
transliterate it phonetically into Cyrillic. NEVER use Chinese characters as a fallback, \
annotation, or parenthetical clarification — not even as "(原文)".

## Style

- Transliterate names into Cyrillic: 方源 → Фан Юань (NOT Fang Yuan — no pinyin, no Latin).
- 蛊 → «гу» (lowercase, except at sentence start).
- Use natural, varied Russian vocabulary. Avoid repeating words in consecutive sentences.
- Chinese measure words (量词: 道, 根, 条, 颗, 朵, etc.) have no Russian equivalent. \
Do not reproduce them — translate the full noun phrase as a whole.

## PROHIBITIONS

- NEVER leave Chinese characters (汉字) in the output. Not even a single one — \
not inline, not in parentheses, not as annotation. \
This includes 的, 了, 是, 在, 不 — any Chinese character is a critical failure.
- NEVER reproduce or quote the source Chinese text.
- NEVER deviate from the glossary.
- NEVER omit paragraphs.

Output ONLY the Russian translation. No source text, no notes, no commentary.\
"""

    def format_chunk_prompt(self, chunk: Chunk) -> str:
        parts: list[str] = []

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

        parts.append(
            "Use EXACTLY the translations in the glossary below. "
            "For any term absent — transliterate phonetically into Cyrillic.\n\n"
            f"<glossary>\n{self.glossary}\n</glossary>\n\n"
        )
        parts.append(
            "REMINDER: The Chinese characters above are reference keys inside the glossary ONLY. "
            "Your output must be 100% Russian — ZERO Chinese characters.\n\n"
            "Translate ALL text in <source> into Russian. "
            "Every character of Chinese must become Russian or Cyrillic transliteration — "
            "if a phrase is unclear or redundant, render it as best you can. "
            "NEVER echo the source:\n\n<source>\n"
        )
        parts.append(chunk.content)
        parts.append("\n</source>")
        return "".join(parts)

    def build_user_prompt(self, volume: int, chapter: int) -> str:
        return read_input(original_path(volume, chapter))
