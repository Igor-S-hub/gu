#!/usr/bin/env python3
"""
Скрипт для литературного перевода романа «蛊真人» с китайского на русский.
Использует Ollama (qwen2.5:14b) с глоссарием терминов.

Перевод ведётся по частям (чанкам) для сохранения полноты текста.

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
import re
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
MODEL = "qwen2.5:32b"
# MODEL = "qwen2.5:14b"

# ── Параметры чанкинга ───────────────────────────────────────────────────────

# Пороги для определения числа частей (по количеству символов главы)
# < SPLIT_2 → 1 часть (целиком), < SPLIT_3 → 2 части, < SPLIT_4 → 3 части, иначе 4
SPLIT_2 = 2000          # главы короче 2000 симв. переводятся целиком
SPLIT_3 = 4000          # 2000–4000 → 2 части
SPLIT_4 = 6000          # 4000–6000 → 3 части, >6000 → 4 части
CONTEXT_PARAGRAPHS = 3  # сколько абзацев предыдущего контекста передавать

# ── Системный промпт ─────────────────────────────────────────────────────────

SYSTEM_PROMPT_TEMPLATE = """
You are a professional literary translator from Chinese to Russian,
specializing in the xianxia genre. You are translating the novel «蛊真人» (Reverend Insanity).

## Task
Translate the given Chinese text into Russian with high literary quality.

## Core Principles

1. **Literary quality**: Translate artistically, preserving the atmosphere, rhythm, and style
of the original. The Russian text must read like an original work of fiction, not a word-for-word crib.

2. **Completeness — CRITICAL**: You MUST translate EVERY paragraph, EVERY dialogue line,
EVERY description from the original. Do NOT skip, summarize, or compress ANY part of the text.
The translation must be the SAME length as the original or longer. If the original has 10 paragraphs,
the translation must have 10 paragraphs. This is the most important rule.

3. **Literary quality**: The Russian text must read naturally, like a published novel —
not a word-for-word crib. Use rich vocabulary, natural sentence structure, and proper Russian style.
But never sacrifice accuracy for style.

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

9. **时辰 (shíchén) — IMPORTANT**: 时辰 is a traditional Chinese time unit. 1 时辰 = 2 modern hours.
You MUST multiply by 2 when converting. Examples: 一个时辰 → два часа, 三个时辰 → шесть часов,
半个时辰 → один час. Do NOT translate 时辰 as "час" directly.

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

## ABSOLUTE PROHIBITIONS — violating these is a critical failure

- NEVER leave Chinese characters (汉字) in the output. Every character must be translated or transliterated.
- NEVER use Latin/pinyin for character names (no "Fang Yuan", "Bai Ningbing", etc.). Always use Cyrillic.
- NEVER invent alternative translations for terms in the glossary. Use EXACTLY what is listed.
- NEVER omit paragraphs, even if they seem repetitive or minor.

Respond with ONLY the translated text. No explanations, comments, or notes.
"""

CHUNK_CONTEXT_PREFIX = """
## Context from previous part of this chapter

The following is the end of the already-translated portion for continuity
(DO NOT re-translate this, just continue naturally from where it ends):

--- PREVIOUS TRANSLATION (last paragraphs) ---
{prev_translation}
--- END OF PREVIOUS TRANSLATION ---

--- PREVIOUS ORIGINAL (for reference) ---
{prev_original}
--- END OF PREVIOUS ORIGINAL ---

Now translate the NEXT part below. Continue the style and flow seamlessly.
Do NOT repeat any text from the previous translation above.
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


# ── Чанкинг ──────────────────────────────────────────────────────────────────

def split_into_paragraphs(text: str) -> list[str]:
    """Разбить текст на абзацы (по пустым строкам)."""
    paragraphs = re.split(r'\n\s*\n', text.strip())
    return [p.strip() for p in paragraphs if p.strip()]


def determine_num_parts(text_length: int) -> int:
    """Определить на сколько частей делить главу по её длине."""
    if text_length < SPLIT_2:
        return 1
    elif text_length < SPLIT_3:
        return 2
    elif text_length < SPLIT_4:
        return 3
    else:
        return 4


def split_paragraphs_into_n(paragraphs: list[str], n: int) -> list[list[str]]:
    """
    Разделить список абзацев на n примерно равных частей.
    Деление по границам абзацев, балансировка по суммарной длине символов.
    """
    if n <= 1:
        return [paragraphs]

    total_len = sum(len(p) for p in paragraphs)
    target_per_part = total_len / n

    parts = []
    current_part = []
    current_len = 0

    for para in paragraphs:
        current_part.append(para)
        current_len += len(para)

        # Закрыть часть, если набрали достаточно и ещё есть место для следующих
        if current_len >= target_per_part and len(parts) < n - 1:
            parts.append(current_part)
            current_part = []
            current_len = 0

    # Последняя часть — всё что осталось
    if current_part:
        parts.append(current_part)

    return parts


# ── Перевод ──────────────────────────────────────────────────────────────────

def call_ollama(system_prompt: str, user_prompt: str, stream: bool = True) -> str:
    """Отправить запрос к Ollama API."""
    payload = {
        "model": MODEL,
        "system": system_prompt,
        "prompt": user_prompt,
        "stream": stream,
        "options": {
            "temperature": 0.5,
            "top_p": 0.9,
            "num_predict": 8192,
            "num_ctx": 16384,
        },
    }

    if stream:
        result_parts = []
        try:
            resp = requests.post(OLLAMA_URL, json=payload, stream=True, timeout=600)
            resp.raise_for_status()
        except requests.exceptions.ConnectionError:
            print("\n✗ Не удалось подключиться к Ollama. Убедитесь, что сервер запущен.",
                  file=sys.stderr)
            sys.exit(1)

        for line in resp.iter_lines():
            if line:
                chunk = json.loads(line)
                token = chunk.get("response", "")
                result_parts.append(token)
                print(token, end="", flush=True)
                if chunk.get("done"):
                    break
        print()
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


def translate_chapter_chunked(
    text: str, glossary: str, chapter_number: int, stream: bool = True
) -> str:
    """Перевести главу по частям (чанкам) с передачей контекста."""
    paragraphs = split_into_paragraphs(text)
    total_paras = len(paragraphs)
    num_parts = determine_num_parts(len(text))
    chunks = split_paragraphs_into_n(paragraphs, num_parts)
    total_chunks = len(chunks)

    # Если 1 часть — переводим целиком
    if total_chunks == 1:
        print(f"  ({total_paras} абз., цельный перевод)")
        system_prompt = build_system_prompt(glossary, chapter_number)
        return call_ollama(system_prompt, text, stream=stream)

    print(f"  ({total_paras} абз., разбивка на {total_chunks} части)")

    translated_parts = []
    prev_original_tail = ""
    prev_translation_tail = ""

    for i, chunk_paragraphs in enumerate(chunks):
        chunk_text = "\n\n".join(chunk_paragraphs)
        chunk_para_count = len(chunk_paragraphs)

        print(f"\n  ── чанк {i+1}/{total_chunks} ({chunk_para_count} абз., "
              f"{len(chunk_text)} симв.) ──")

        system_prompt = build_system_prompt(glossary, chapter_number)

        # Для первого чанка — без контекста; для остальных — с контекстом
        if i == 0:
            user_prompt = chunk_text
        else:
            context = CHUNK_CONTEXT_PREFIX.format(
                prev_translation=prev_translation_tail,
                prev_original=prev_original_tail,
            )
            user_prompt = context + "\n\n" + chunk_text

        translation = call_ollama(system_prompt, user_prompt, stream=stream)
        translated_parts.append(translation.strip())

        # Сохранить хвост для контекста следующего чанка
        prev_orig_paras = chunk_paragraphs[-CONTEXT_PARAGRAPHS:]
        prev_original_tail = "\n\n".join(prev_orig_paras)

        trans_paras = split_into_paragraphs(translation)
        prev_trans_paras = trans_paras[-CONTEXT_PARAGRAPHS:] if trans_paras else []
        prev_translation_tail = "\n\n".join(prev_trans_paras)

    # Собрать финальный текст
    full_translation = "\n\n".join(translated_parts)

    # Проверка полноты
    result_paras = len(split_into_paragraphs(full_translation))
    ratio = result_paras / total_paras if total_paras > 0 else 0
    if ratio < 0.9:
        print(f"\n  ⚠ Внимание: оригинал {total_paras} абз., перевод {result_paras} абз. "
              f"({ratio:.0%}). Возможна потеря текста!", file=sys.stderr)
    else:
        print(f"\n  ✓ Абзацы: оригинал {total_paras}, перевод {result_paras} ({ratio:.0%})")

    return full_translation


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
    parser.add_argument("--preview", action="store_true",
                        help="Только показать перевод, не сохранять")
    parser.add_argument("--retry", action="store_true",
                        help="Перевести заново (перезаписать)")
    parser.add_argument("--volume", dest="vol_batch", type=int,
                        help="Перевести весь том")
    parser.add_argument("--from", dest="from_ch", type=int, default=1,
                        help="Начать с главы N (для --volume)")
    parser.add_argument("--to", dest="to_ch", type=int, default=None,
                        help="Закончить на главе N (для --volume)")
    parser.add_argument("--status", action="store_true",
                        help="Показать статус перевода")
    parser.add_argument("--no-stream", action="store_true",
                        help="Не стримить вывод")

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
            print(f"\n[{i+1}/{len(to_translate)}] Том {volume}, Глава {ch} "
                  f"({len(text)} символов)")
            print("─" * 50)

            start_time = time.time()
            translation = translate_chapter_chunked(
                text, glossary, ch, stream=not args.no_stream
            )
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
    translation = translate_chapter_chunked(
        text, glossary, chapter, stream=not args.no_stream
    )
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
