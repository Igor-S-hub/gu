#!/usr/bin/env python3
"""
Скрипт для литературного перевода романа «蛊真人» с китайского на русский.
Использует Ollama (qwen2.5:14b) с глоссарием терминов.

Использование:
    python3 translate.py --preview VOLUME CHAPTER    # перевести одну главу и показать результат
    python3 translate.py VOLUME CHAPTER              # перевести одну главу и сохранить
    python3 translate.py --volume VOLUME              # перевести весь том
    python3 translate.py --volume VOLUME --from 50    # перевести том начиная с главы 50
    python3 translate.py --status                     # показать статус перевода
    python3 translate.py --retry VOLUME CHAPTER       # перевести заново (перезаписать)
"""

import argparse
import json
import sys
import time
import requests
from pathlib import Path

# ── Пути ──────────────────────────────────────────────────────────────────────

BASE_DIR = Path(__file__).parent
ORIGINAL_DIR = BASE_DIR / "original"
TRANSLATED_DIR = BASE_DIR / "translated"
GLOSSARY_PATH = BASE_DIR / "glossary.md"
PROGRESS_PATH = BASE_DIR / "progress.json"

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "qwen2.5:14b"

# ── Системный промпт ─────────────────────────────────────────────────────────

SYSTEM_PROMPT_TEMPLATE = """
You are a professional literary translator from Chinese to Russian,
specializing in the xianxia genre. You are translating the novel «蛊真人» (Reverend Insanity).

## Task
Translate the given chapter from Chinese into Russian with high literary quality.

## Core Principles

1. **Literary quality**: Translate artistically, preserving the atmosphere, rhythm, and style
of the original. The Russian text must read like an original work of fiction, not a word-for-word crib.

2. **Completeness — CRITICAL**: You MUST translate EVERY paragraph, EVERY dialogue line,
EVERY description from the original. Do NOT skip, summarize, or compress ANY part of the text.
The translation must be the SAME length as the original or longer. If the original has 50 paragraphs,
the translation must have 50 paragraphs. This is the most important rule.

3. **Accuracy**: Convey all semantic nuances of the original. Do not add anything that is not in the source.

4. **Dialogue**: Preserve each character's speech patterns. Rough speech must stay rough,
elevated speech must stay elevated. Use natural Russian expressions, not calques from Chinese.

5. **Poetry and idioms**: Translate classical Chinese expressions (成语) and poems
by conveying the poetic meaning, not word-for-word. Adapt imagery for the Russian reader
while preserving the spirit of the original.

6. **Chapter headings**: Translate it.

7. **Formatting**: Preserve the paragraph structure exactly as in the original.
Do NOT add translator's notes, comments, or explanations — output ONLY the translated text.

8. **Pronouns and gender**: Chinese often omits gender. Determine character gender from context
and use correct Russian pronouns, adjective endings, and verb forms.

9. **时辰 (shíchén)**: This is a traditional Chinese time unit equal to 2 modern hours.
Convert it to hours and use standard modern time.

## Mandatory glossary

You MUST use the following translations for these terms. This is critical for consistency
across the entire novel:

{glossary_text}

## Style guidelines

- Transliterate character names into Cyrillic (e.g. 方源 → Фан Юань).
- The word 蛊 (gǔ) is always translated as «гу» (lowercase, except at the start of a sentence).
- Use rich, varied Russian vocabulary. Avoid repeating the same words in consecutive sentences.
- Convey characters' inner world with the same depth as the original.
- Translate internal monologue naturally: 他心中 → «подумал он», «мысль промелькнула», etc.

Respond with ONLY the translated text. No explanations, comments, or notes.
"""


def load_glossary() -> str:
    """Загрузить глоссарий из markdown."""
    if not GLOSSARY_PATH.exists():
        print("⚠ Глоссарий не найден, перевод без глоссария.", file=sys.stderr)
        return ""
    return GLOSSARY_PATH.read_text(encoding="utf-8")


def build_system_prompt(glossary_text: str, chapter_number: int) -> str:
    """Собрать финальный системный промпт с глоссарием и номером главы."""
    prompt = SYSTEM_PROMPT_TEMPLATE.format(glossary_text=glossary_text)
    prompt += f"\nThe chapter number for this translation is: {chapter_number}\n"
    return prompt


def get_chapter_path(volume: int, chapter: int) -> Path:
    """Путь к файлу оригинала главы."""
    return ORIGINAL_DIR / f"volume {volume}" / f"{chapter}.md"


def get_translated_path(volume: int, chapter: int) -> Path:
    """Путь к файлу перевода главы."""
    return TRANSLATED_DIR / f"volume {volume}" / f"{chapter}.md"


def list_chapters(volume: int) -> list[int]:
    """Список номеров глав в томе."""
    vol_dir = ORIGINAL_DIR / f"volume {volume}"
    if not vol_dir.exists():
        return []
    chapters = []
    for f in vol_dir.iterdir():
        if f.suffix == ".md":
            try:
                chapters.append(int(f.stem))
            except ValueError:
                pass
    return sorted(chapters)


def load_progress() -> dict:
    """Загрузить прогресс перевода."""
    if PROGRESS_PATH.exists():
        with open(PROGRESS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_progress(progress: dict):
    """Сохранить прогресс перевода."""
    with open(PROGRESS_PATH, "w", encoding="utf-8") as f:
        json.dump(progress, f, ensure_ascii=False, indent=2)


def mark_done(progress: dict, volume: int, chapter: int):
    """Отметить главу как переведённую."""
    key = f"v{volume}"
    if key not in progress:
        progress[key] = []
    if chapter not in progress[key]:
        progress[key].append(chapter)
        progress[key].sort()
    save_progress(progress)


def is_done(progress: dict, volume: int, chapter: int) -> bool:
    """Проверить, переведена ли глава."""
    key = f"v{volume}"
    return chapter in progress.get(key, [])


def translate_chapter(
    text: str, system_prompt: str, stream: bool = True
) -> str:
    """Отправить главу на перевод через Ollama API."""
    payload = {
        "model": MODEL,
        "system": system_prompt,
        "prompt": text,
        "stream": stream,
        "options": {
            "temperature": 0.3,
            "top_p": 0.9,
            "num_predict": 16384,
            "num_ctx": 32768,
        },
    }

    if stream:
        result_parts = []
        try:
            resp = requests.post(OLLAMA_URL, json=payload, stream=True, timeout=600)
            resp.raise_for_status()
        except requests.exceptions.ConnectionError:
            print("\n✗ Не удалось подключиться к Ollama. Убедитесь, что сервер запущен.", file=sys.stderr)
            sys.exit(1)

        for line in resp.iter_lines():
            if line:
                chunk = json.loads(line)
                token = chunk.get("response", "")
                result_parts.append(token)
                print(token, end="", flush=True)
                if chunk.get("done"):
                    break
        print()  # Новая строка после стриминга
        return "".join(result_parts)
    else:
        try:
            resp = requests.post(OLLAMA_URL, json=payload, timeout=600)
            resp.raise_for_status()
        except requests.exceptions.ConnectionError:
            print("\n✗ Не удалось подключиться к Ollama.", file=sys.stderr)
            sys.exit(1)
        data = resp.json()
        return data.get("response", "")


def show_status():
    """Показать статус перевода по томам."""
    progress = load_progress()
    print("=" * 60)
    print("  Статус перевода «蛊真人» → русский")
    print("=" * 60)
    total_done = 0
    total_chapters = 0
    for vol in range(1, 7):
        chapters = list_chapters(vol)
        if not chapters:
            continue
        done = progress.get(f"v{vol}", [])
        total_done += len(done)
        total_chapters += len(chapters)
        pct = len(done) / len(chapters) * 100 if chapters else 0
        bar_len = 30
        filled = int(bar_len * pct / 100)
        bar = "█" * filled + "░" * (bar_len - filled)
        print(f"\n  Том {vol}: [{bar}] {pct:5.1f}%  ({len(done)}/{len(chapters)})")
    print(f"\n  {'─' * 56}")
    overall_pct = total_done / total_chapters * 100 if total_chapters else 0
    print(f"  Всего: {total_done}/{total_chapters} глав ({overall_pct:.1f}%)")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Перевод романа «蛊真人» с китайского на русский"
    )
    parser.add_argument("volume", type=int, nargs="?", help="Номер тома (1-6)")
    parser.add_argument("chapter", type=int, nargs="?", help="Номер главы")
    parser.add_argument("--preview", action="store_true", help="Только показать перевод, не сохранять")
    parser.add_argument("--retry", action="store_true", help="Перевести заново (перезаписать)")
    parser.add_argument("--volume", dest="vol_batch", type=int, help="Перевести весь том")
    parser.add_argument("--from", dest="from_ch", type=int, default=1, help="Начать с главы N (для --volume)")
    parser.add_argument("--to", dest="to_ch", type=int, default=None, help="Закончить на главе N (для --volume)")
    parser.add_argument("--status", action="store_true", help="Показать статус перевода")
    parser.add_argument("--no-stream", action="store_true", help="Не стримить вывод")

    args = parser.parse_args()

    if args.status:
        show_status()
        return

    # Загрузить глоссарий
    glossary = load_glossary()

    # Режим пакетного перевода тома
    if args.vol_batch is not None:
        volume = args.vol_batch
        chapters = list_chapters(volume)
        if not chapters:
            print(f"✗ Том {volume} не найден.", file=sys.stderr)
            sys.exit(1)

        progress = load_progress()
        to_translate = [
            ch for ch in chapters
            if ch >= args.from_ch
            and (args.to_ch is None or ch <= args.to_ch)
            and (args.retry or not is_done(progress, volume, ch))
        ]

        if not to_translate:
            print(f"✓ Все главы тома {volume} уже переведены.")
            return

        print(f"Том {volume}: {len(to_translate)} глав к переводу")
        print(f"Главы: {to_translate[0]}–{to_translate[-1]}")
        print("─" * 50)

        for i, ch in enumerate(to_translate):
            src = get_chapter_path(volume, ch)
            dst = get_translated_path(volume, ch)

            text = src.read_text(encoding="utf-8")
            print(f"\n[{i+1}/{len(to_translate)}] Том {volume}, Глава {ch} ({len(text)} символов)")
            print("─" * 50)

            start_time = time.time()
            system_prompt = build_system_prompt(glossary, ch)
            translation = translate_chapter(text, system_prompt, stream=not args.no_stream)
            elapsed = time.time() - start_time

            # Сохранить
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(translation.strip(), encoding="utf-8")
            mark_done(progress, volume, ch)

            print(f"✓ Сохранено: {dst} ({elapsed:.0f} сек)")

        print(f"\n{'═' * 50}")
        print(f"✓ Том {volume}: перевод завершён")
        return

    # Режим одной главы
    if args.volume is None or args.chapter is None:
        parser.print_help()
        sys.exit(1)

    volume = args.volume
    chapter = args.chapter

    src = get_chapter_path(volume, chapter)
    if not src.exists():
        print(f"✗ Глава не найдена: {src}", file=sys.stderr)
        sys.exit(1)

    progress = load_progress()

    if not args.retry and not args.preview and is_done(progress, volume, chapter):
        dst = get_translated_path(volume, chapter)
        print(f"✓ Глава уже переведена: {dst}")
        print("  Используйте --retry для повторного перевода.")
        return

    text = src.read_text(encoding="utf-8")
    print(f"Том {volume}, Глава {chapter} ({len(text)} символов)")
    print("─" * 50)

    start_time = time.time()
    system_prompt = build_system_prompt(glossary, chapter)
    translation = translate_chapter(text, system_prompt, stream=not args.no_stream)
    elapsed = time.time() - start_time

    if args.preview:
        print(f"\n{'─' * 50}")
        print(f"(Предпросмотр, {elapsed:.0f} сек, не сохранено)")
    else:
        dst = get_translated_path(volume, chapter)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(translation.strip(), encoding="utf-8")
        mark_done(progress, volume, chapter)
        print(f"\n✓ Сохранено: {dst} ({elapsed:.0f} сек)")


if __name__ == "__main__":
    main()
