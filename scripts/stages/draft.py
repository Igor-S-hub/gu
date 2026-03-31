"""Этап 1 — Черновой перевод (CN → RU).

Модель: qwen2.5:32b — лучшее понимание китайского среди доступных на Ollama.
Температура: 0.3 — низкая, приоритет точности и полноты над стилем.
Контекст: 16384 — глава + системный промпт + вывод.
"""

from chunker import TextChunker, Chunk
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
        return 1.5  # CN → RU: русский текст объёмнее китайского

    @property
    def system_prompt(self) -> str:
        return f"""\
You are a professional literary translator from Chinese to Russian, \
specializing in the xianxia (仙侠) genre. You are translating the novel \
«蛊真人» (Reverend Insanity / Gu Zhen Ren).

## Task

Translate the given Chinese text into Russian. This is a DRAFT translation — \
your absolute priority is COMPLETENESS and ACCURACY. Literary polish is secondary.

## Rules

1. **COMPLETENESS — CRITICAL**: Translate EVERY paragraph, EVERY dialogue line, \
EVERY description. If the original has 10 paragraphs, your translation has 10 paragraphs. \
NEVER skip, summarize, or compress any part.

2. **Accuracy**: Convey the full meaning of every sentence. Do not add information \
not present in the original. Do not omit details even if they seem repetitive.

3. **Dialogue**: Preserve each character's speech patterns. Rough speech stays rough, \
elevated speech stays elevated.

4. **Poetry and idioms**: Translate 成语 and classical expressions by meaning, not literally. \
Adapt imagery for the Russian reader while preserving the spirit.

5. **Chapter heading**: Translate it.

6. **Paragraph structure**: Preserve exactly as in the original.

7. **Gender**: Chinese often omits gender markers. Determine gender from context and use \
correct Russian grammatical forms (pronouns, adjective/verb endings).

8. **时辰 (shíchén)**: 1 时辰 = 2 modern hours. ALWAYS multiply by 2. \
一个时辰 → два часа, 三个时辰 → шесть часов, 半个时辰 → один час.

## Mandatory glossary

Use EXACTLY these translations. NEVER invent alternatives:

{self.glossary}

## Style

- Transliterate names into Cyrillic: 方源 → Фан Юань (NOT Fang Yuan).
- 蛊 → «гу» (lowercase, except at sentence start).
- Use natural, varied Russian vocabulary. Avoid repeating words in consecutive sentences.

## PROHIBITIONS

- NEVER leave Chinese characters (汉字) in the output. Not even a single one. \
This includes 的, 了, 是, 在, 不 — any Chinese character is a critical failure.
- NEVER reproduce or quote the source Chinese text.
- NEVER use Latin or pinyin for names.
- NEVER deviate from the glossary.
- NEVER omit paragraphs.

Output ONLY the Russian translation. No source text, no notes, no commentary.\
"""

    def make_chunks(self, volume: int, chapter: int, chunker: TextChunker) -> list[Chunk]:
        """Для draft context_paragraphs=0: китайский контекст загрязняет вывод."""
        text = self.build_user_prompt(volume, chapter)
        no_ctx_chunker = TextChunker(
            num_ctx=chunker.num_ctx,
            system_prompt="",  # уже учтён в chunker._system_tokens
            output_ratio=self.output_ratio,
            context_paragraphs=0,
        )
        # Сохраняем system_tokens из оригинального chunker
        no_ctx_chunker._system_tokens = chunker._system_tokens
        return no_ctx_chunker.make_chunks(text)

    def build_user_prompt(self, volume: int, chapter: int) -> str:
        return read_input(original_path(volume, chapter))
