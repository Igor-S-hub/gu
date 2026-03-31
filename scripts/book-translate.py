#!/usr/bin/env python3
"""
Pipeline литературного перевода «蛊真人» (5 этапов).

Этапы:
  draft      — 1. Черновой перевод (CN → RU)
  edit       — 2. Авторедактура
  verify     — 3. Верификация
  literary   — 4. Литературная редактура
  proofread  — 5. Корректура
  full       — все этапы последовательно

Использование:
  book-translate.py --stage draft 1 5
  book-translate.py --stage full 1 5 --resume
  book-translate.py --stage draft --volume 1 --from 5 --to 20
  book-translate.py --status
"""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from chunker import TextChunker  # noqa: E402
from llm import LlmConnectionError, LlmHandler, LlmModelNotFoundError  # noqa: E402
from paths import BASE_DIR, final_path, list_original_chapters, stage_path  # noqa: E402
from stages import STAGE_LLM_CONFIG  # noqa: E402

LOG_PATH = BASE_DIR / "translate.log"

logger = logging.getLogger("translate")


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.FileHandler(LOG_PATH, encoding="utf-8"),
        ],
    )

PIPELINE = ["draft", "edit", "verify", "literary", "proofread"]
STAGES = PIPELINE + ["full"]


# ── Progress ──────────────────────────────────────────────────────────────────

class Progress:
    def __init__(self, path: Path = BASE_DIR / "progress.json") -> None:
        self._path = path
        self._data: dict = self._load()

    def _load(self) -> dict:
        if not self._path.exists():
            return {}
        data = json.loads(self._path.read_text(encoding="utf-8"))
        # Старый формат: значения — списки int, а не dict. Сбрасываем.
        if data and not isinstance(next(iter(data.values())), dict):
            return {}
        return data

    def save(self) -> None:
        self._path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def mark_done(self, volume: int, chapter: int, stage: str) -> None:
        v, c = str(volume), str(chapter)
        done = self._data.setdefault(v, {}).setdefault(c, [])
        if stage not in done:
            done.append(stage)

    def is_done(self, volume: int, chapter: int, stage: str) -> bool:
        return stage in self._data.get(str(volume), {}).get(str(chapter), [])

    def volumes(self) -> list[int]:
        return sorted(self._data, key=int)

    def chapters(self, volume: int) -> list[int]:
        return sorted(self._data.get(str(volume), {}), key=int)

    def stages_done(self, volume: int, chapter: int) -> list[str]:
        return self._data.get(str(volume), {}).get(str(chapter), [])


# ── Paths ─────────────────────────────────────────────────────────────────────

def output_path(stage: str, volume: int, chapter: int) -> Path:
    """Куда записывать результат этапа.

    proofread — финальный перевод в translated/; остальные — в stages/{stage}/.
    """
    if stage == "proofread":
        return final_path(volume, chapter)
    return stage_path(stage, volume, chapter)


# ── Handler ───────────────────────────────────────────────────────────────────

def has_cjk(text: str) -> bool:
    """Вернуть True если в тексте есть иероглифы CJK."""
    return any(
        0x4E00 <= ord(ch) <= 0x9FFF
        or 0x3400 <= ord(ch) <= 0x4DBF
        for ch in text
    )


def make_handler(stage: str) -> LlmHandler:
    cfg = STAGE_LLM_CONFIG[stage]
    sizing_chunker = TextChunker(
        num_ctx=cfg.options.get("num_ctx", 16384),
        system_prompt=cfg.system_prompt,
        output_ratio=cfg.output_ratio,
        max_chunk_tokens=cfg.max_chunk_tokens,
    )
    options = {**cfg.options, "num_predict": sizing_chunker.num_predict}
    return LlmHandler(
        system_prompt=cfg.system_prompt,
        model=cfg.model,
        options=options,
        stream=True,
    )


# ── Stage execution ───────────────────────────────────────────────────────────

def run_stage(
    stage: str,
    volume: int,
    chapter: int,
    handler: LlmHandler,
    progress: Progress,
    *,
    preview: bool = False,
    skip_if_done: bool = True,
) -> None:
    if skip_if_done and progress.is_done(volume, chapter, stage):
        print(f"  [{stage}] {volume}/{chapter} — пропуск (уже выполнено)")
        logger.info("[%s] том %s гл %s — пропуск (уже выполнено)", stage, volume, chapter)
        return

    cfg = STAGE_LLM_CONFIG[stage]

    # Разбиваем вход на чанки с учётом контекстного окна
    chunker = TextChunker(
        num_ctx=cfg.options.get("num_ctx", 16384),
        system_prompt=cfg.system_prompt,
        output_ratio=cfg.output_ratio,
        context_paragraphs=cfg.context_paragraphs,
        max_chunk_tokens=cfg.max_chunk_tokens,
    )
    chunks = cfg.make_chunks(volume, chapter, chunker)

    logger.info("[%s] том %s гл %s — начало (%d чанк(ов))", stage, volume, chapter, len(chunks))

    if len(chunks) == 1:
        print(f"  [{stage}] {volume}/{chapter} — запуск…", flush=True)
        result = handler(cfg.format_chunk_prompt(chunks[0]))
    else:
        print(
            f"  [{stage}] {volume}/{chapter} — разбивка на {len(chunks)} частей",
            flush=True,
        )
        results: list[str] = []
        for chunk in chunks:
            print(
                f"  [{stage}] {volume}/{chapter} "
                f"часть {chunk.index + 1}/{chunk.total}…",
                flush=True,
            )
            logger.info(
                "[%s] том %s гл %s — чанк %d/%d",
                stage, volume, chapter, chunk.index + 1, chunk.total,
            )
            part = handler(cfg.format_chunk_prompt(chunk))
            if has_cjk(part):
                msg = (
                    f"[{stage}] том {volume} гл {chapter} чанк {chunk.index + 1}"
                    f"/{chunk.total} — WARNING: иероглифы в выводе"
                )
                print(f"\n  ⚠  {msg}", flush=True)
                logger.warning(msg)
            results.append(part)
        result = "\n\n".join(results)

    if preview:
        print(result)
        logger.info("[%s] том %s гл %s — preview, не сохранено", stage, volume, chapter)
        return

    out = output_path(stage, volume, chapter)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(result, encoding="utf-8")
    print(f"  [{stage}] {volume}/{chapter} → {out.relative_to(BASE_DIR)}")
    logger.info("[%s] том %s гл %s — готово → %s", stage, volume, chapter, out.relative_to(BASE_DIR))

    progress.mark_done(volume, chapter, stage)
    progress.save()


# ── Status ────────────────────────────────────────────────────────────────────

def show_status() -> None:
    progress = Progress()
    if not progress.volumes():
        print("Прогресс пуст.")
        return
    abbr = {"draft": "DR", "edit": "ED", "verify": "VF", "literary": "LT", "proofread": "PR"}
    header = "  ".join(abbr[s] for s in PIPELINE)
    print(f"{'Гл.':>8}  {header}")
    for vol in progress.volumes():
        print(f"Том {vol}:")
        for ch in progress.chapters(vol):
            done = progress.stages_done(vol, ch)
            marks = "  ".join(
                f"[{abbr[s]}]" if s in done else f" {abbr[s]} " for s in PIPELINE
            )
            print(f"  {ch:>6}:  {marks}")


# ── CLI ───────────────────────────────────────────────────────────────────────

def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="book-translate",
        description="Pipeline литературного перевода «蛊真人»",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
примеры:
  %(prog)s --stage draft 1 5                    черновик главы 5, том 1
  %(prog)s --stage draft 1 5 --preview          показать, не сохранять
  %(prog)s --stage full 1 5                     все этапы для главы 5
  %(prog)s --stage full 1 5 --resume            продолжить с незавершённого
  %(prog)s --stage draft --volume 1             черновик всего тома 1
  %(prog)s --stage full --volume 1 --from 50   с главы 50 до конца
  %(prog)s --status                             прогресс по всем этапам
        """,
    )

    p.add_argument(
        "--stage", choices=STAGES, metavar="STAGE",
        help=f"Этап для запуска: {{{', '.join(STAGES)}}}",
    )
    p.add_argument("volume", type=int, nargs="?", metavar="VOLUME",
                   help="Номер тома")
    p.add_argument("chapter", type=int, nargs="?", metavar="CHAPTER",
                   help="Номер главы")
    p.add_argument("--volume", dest="vol_batch", type=int, metavar="VOLUME",
                   help="Пакетный режим: обработать весь том")
    p.add_argument("--from", dest="from_ch", type=int, default=None, metavar="N",
                   help="Начать с главы N (только с --volume)")
    p.add_argument("--to", dest="to_ch", type=int, default=None, metavar="N",
                   help="Закончить на главе N (только с --volume)")
    p.add_argument("--resume", action="store_true",
                   help="Пропустить уже выполненные этапы (только --stage full)")
    p.add_argument("--retry", action="store_true",
                   help="Повторить этап, даже если уже выполнен")
    p.add_argument("--preview", action="store_true",
                   help="Показать результат, не сохранять (только одна глава)")
    p.add_argument("--status", action="store_true",
                   help="Показать прогресс по всем этапам и выйти")

    return p


def validate(args: argparse.Namespace, p: argparse.ArgumentParser) -> None:
    if args.status:
        return

    if not args.stage:
        p.error("--stage обязателен")

    has_chapter = args.volume is not None and args.chapter is not None
    has_batch = args.vol_batch is not None

    if not has_chapter and not has_batch:
        p.error("укажите том и главу (VOLUME CHAPTER) или --volume VOLUME")

    if has_chapter and has_batch:
        p.error("нельзя одновременно передать VOLUME CHAPTER и --volume")

    if (args.from_ch is not None or args.to_ch is not None) and not has_batch:
        p.error("--from и --to работают только с --volume")

    if args.preview and has_batch:
        p.error("--preview доступен только для одной главы")

    if args.resume and args.retry:
        p.error("--resume и --retry несовместимы")

    if args.resume and args.stage != "full":
        p.error("--resume имеет смысл только для --stage full")

    if args.resume and args.from_ch is not None:
        p.error("--resume и --from несовместимы: --resume сам определяет начальную точку")


def main() -> None:
    setup_logging()

    p = parser()
    args = p.parse_args()
    validate(args, p)

    if args.status:
        show_status()
        return

    stages = PIPELINE if args.stage == "full" else [args.stage]

    # Определяем список глав
    if args.volume is not None and args.chapter is not None:
        volume, chapters = args.volume, [args.chapter]
    else:
        volume = args.vol_batch
        all_ch = list_original_chapters(volume)
        lo = args.from_ch or all_ch[0]
        hi = args.to_ch or all_ch[-1]
        chapters = [c for c in all_ch if lo <= c <= hi]

    progress = Progress()

    # full без --resume перезапускает всё; одиночный этап и full --resume — пропускают готовые
    skip_if_done = args.resume or args.stage != "full"
    if args.retry:
        skip_if_done = False

    # Создаём обработчики один раз (запускает Ollama один раз)
    try:
        handlers = {stage: make_handler(stage) for stage in stages}
    except (LlmConnectionError, LlmModelNotFoundError) as e:
        logger.error("Ошибка подключения к LLM: %s", e)
        print(e, file=sys.stderr)
        sys.exit(1)

    logger.info(
        "=== Запуск: этап(ы)=%s том=%s главы=%s..%s (%d шт) ===",
        "+".join(stages), volume, chapters[0], chapters[-1], len(chapters),
    )
    try:
        for stage in stages:
            logger.info("--- Этап [%s] том %s: начало ---", stage, volume)
            for chapter in chapters:
                logger.info("Глава %s том %s — начало", chapter, volume)
                run_stage(
                    stage, volume, chapter,
                    handlers[stage], progress,
                    preview=args.preview,
                    skip_if_done=skip_if_done,
                )
                logger.info("Глава %s том %s — конец", chapter, volume)
            logger.info("--- Этап [%s] том %s: конец ---", stage, volume)
    except (LlmConnectionError, LlmModelNotFoundError) as e:
        logger.error("Ошибка LLM во время обработки: %s", e)
        print(e, file=sys.stderr)
        sys.exit(1)
    except FileNotFoundError as e:
        logger.error("Файл не найден: %s", e)
        print(e, file=sys.stderr)
        sys.exit(1)
    logger.info("=== Завершено: этап(ы)=%s том=%s ===", "+".join(stages), volume)


if __name__ == "__main__":
    main()
