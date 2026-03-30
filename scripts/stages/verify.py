"""Этап 3 — Верификация (сверка оригинала и перевода).

Персона: независимый сверщик. Педант, не доверяет переводчику.
Сравнивает оригинал и перевод построчно.

Модель: qwen2.5:32b — необходимо понимание и китайского, и русского.
Температура: 0.1 — минимальная, строгий аналитический режим.
Контекст: 32768 — оригинал + перевод + исправленный вывод.
"""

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
