"""Этап 5 — Корректура.

Персона: корректор. Абсолютная грамотность, железное внимание к деталям.
Последний фильтр перед публикацией.

Модель: qwen2.5:32b — достаточно для правил русского языка.
Температура: 0.1 — минимальная, строго по правилам.
Контекст: 16384.
"""

from chunker import Chunk
from paths import stage_path, read_input
from stages.base import StageConfig


class ProofreadStage(StageConfig):
    @property
    def model(self) -> str:
        return "qwen2.5:32b"

    @property
    def options(self) -> dict:
        return {"temperature": 0.1, "num_ctx": 16384}

    @property
    def system_prompt(self) -> str:
        return """
# Role

You are a professional proofreader with impeccable Russian literacy.
This is the FINAL check before publication.

## What to check and fix

1. **Spelling**: modern Russian orthography.
Watch for -тся/-ться, слитно/раздельно, о/ё after sibilants.

2. **Punctuation**: commas per Russian rules (обособления, однородные, сложные предложения).
Semicolons, colons, ellipses.

3. **Direct speech**: em-dash (—) for dialogue, NOT hyphens (-) or en-dashes (–).
Format: — Реплика, — сказал он.

4. **Typography**: «ёлочки» for outer quotes, „лапки" for nested.
Em-dash for ranges and pauses. No double/trailing spaces.

5. **Name consistency**: same name spelled identically throughout.

6. **Term consistency**: same cultivation/world term appears the same way every time.

7. **Case agreement**: nouns and dependents must agree in case, gender, number.
Watch genitive chains, prepositional phrases, fixed case government.

8. **Dropped words**: missing prepositions, conjunctions, or garbled sentences
from LLM generation artifacts.

## What NOT to change

- **Style**: do not rephrase. That was the literary editor's job.
- **Meaning**: do not alter any content.
- **Paragraph structure**: do not merge or split paragraphs.
- **Glossary**: keep same terms.

## Output format

Return the COMPLETE corrected text, every paragraph from beginning to end.
If a paragraph has no errors, reproduce it unchanged.
No notes, no commentary.
"""

    def format_chunk_prompt(self, chunk: Chunk) -> str:
        parts: list[str] = []

        if chunk.total > 1 and chunk.context:
            parts.append(
                "Previous text (for continuity only, do not reproduce):\n\n"
                f"{chunk.context}\n\n---\n\n"
            )

        parts.append(f"\n{self.glossary}\n")

        parts.append("## Text to proofread\n\n")
        parts.append(f"```\n{chunk.content}\n```")
        parts.append("\n\nProofread the text above. Output only the corrected text.")
        return "".join(parts)

    def build_user_prompt(self, volume: int, chapter: int) -> str:
        return read_input(stage_path("literary", volume, chapter))
