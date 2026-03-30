"""Этап 2 — Авторедактура.

Персона: тот же переводчик перечитывает свой черновик «глазами читателя».
Работает ТОЛЬКО с русским текстом, без обращения к оригиналу.

Модель: qwen2.5:32b — сильный русский язык, согласованность с этапом 1.
Температура: 0.4 — умеренная свобода для поиска лучших формулировок.
Контекст: 16384.
"""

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
        return f"""\
You are a Russian-language editor reviewing your own draft translation of a xianxia novel. \
You do NOT have the Chinese original — you are working exclusively with the Russian text.

Your mindset: forget that you wrote this. Read it as an ordinary reader would. \
Ask yourself: "Does this sound like Russian? Would a living person say this?"

## What to fix

- **Chinese calques**: Sentence structures that follow Chinese grammar instead of Russian norms \
(e.g. topic-comment order, chain of的-like constructions turned into genitive chains).
- **Awkward phrasing**: Anything that sounds translated rather than written in Russian.
- **Mechanical repetitions**: Same word or construction used multiple times in close proximity.
- **Unnatural dialogue**: Lines that read like subtitles, not speech.
- **Pronoun ambiguity**: Unclear «он»/«она» references — add names or descriptors where needed.

## What NOT to touch

- **Meaning**: Do not change, add, or remove any information.
- **Paragraph count**: Keep exactly the same number of paragraphs.
- **Established terminology**: The following terms are FIXED — do not alter them:

{self.glossary}

- **Character names**: Preserve exactly as written.
- **Genre tone**: This is xianxia. Preserve its weight, seriousness, and atmosphere.

## Output

Return the COMPLETE edited text, from first paragraph to last. \
Not a diff, not a change list — the full text with improvements applied.
No notes, no commentary.\
"""

    def build_user_prompt(self, volume: int, chapter: int) -> str:
        return read_input(stage_path("draft", volume, chapter))
