"""Этап 2 — Авторедактура.

Персона: тот же переводчик перечитывает свой черновик «глазами читателя».
Работает ТОЛЬКО с русским текстом, без обращения к оригиналу.

Модель: qwen2.5:32b — сильный русский язык, согласованность с этапом 1.
Температура: 0.4 — умеренная свобода для поиска лучших формулировок.
Контекст: 16384.
"""

from chunker import Chunk
from paths import stage_path, read_input
from stages.base import StageConfig


class EditStage(StageConfig):
    @property
    def model(self) -> str:
        return "qwen2.5:32b"

    @property
    def options(self) -> dict:
        return {"temperature": 0.4, "num_ctx": 16384}

    @property
    def system_prompt(self) -> str:
        return """
# Role

You are a Russian-language editor reviewing your own draft translation of a xianxia novel.
You do NOT have the Chinese original — you work exclusively with the Russian text.

Mindset: forget you wrote this. Read as an ordinary reader.
Does this sound like Russian? Would a living person say this?

## What to fix

- **Chinese calques**: structures that follow Chinese grammar instead of Russian norms
(topic-comment order, genitive chains from 的-constructions).
- **Awkward phrasing**: anything that sounds translated rather than written in Russian.
- **Mechanical repetitions**: same word or construction used multiple times nearby.
- **Unnatural dialogue**: lines that read like subtitles, not speech.
- **Pronoun ambiguity**: if «он»/«она» is clearly ambiguous, repeat the
character's name — but only when you are certain which character is meant from
the immediate context. When in doubt, leave the pronoun.

## What NOT to touch

- **Meaning**: do not change, add, or remove any information.
- **Paragraph count**: keep exactly the same number of paragraphs.
- **Character names**: preserve exactly as written.
- **Genre tone**: xianxia — preserve its weight, seriousness, and atmosphere.
- **Genre terminology**: terms like «гу», «мастер гу», «апертура», «ци» must be preserved
exactly. A glossary is provided — follow it.

## Output format

Return the COMPLETE edited text, from first paragraph to last.
Not a diff, not a change list — the full text with improvements applied.
No notes, no commentary.
"""

    def format_chunk_prompt(self, chunk: Chunk) -> str:
        parts: list[str] = []

        if chunk.total > 1 and chunk.context:
            parts.append(
                "Previous text (for continuity only, do not reproduce):\n\n"
                f"{chunk.context}\n\n---\n\n"
            )

        parts.append(f"\n{self.glossary}")

        parts.append("## Source\n\n```\n")
        parts.append(chunk.content)
        parts.append("\n```\n\n")

        parts.append("\n\nEdit the text above. Output only the improved Russian text.")
        return "".join(parts)

    def build_user_prompt(self, volume: int, chapter: int) -> str:
        return read_input(stage_path("draft", volume, chapter))
