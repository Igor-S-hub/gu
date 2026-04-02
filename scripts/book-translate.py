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
STAGE_ABBR = {"draft": "DR", "edit": "ED", "verify": "VF", "literary": "LT", "proofread": "PR"}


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

    def volumes(self) -> list[str]:
        return sorted(self._data, key=int)

    def chapters(self, volume: int) -> list[str]:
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

# ── Stage execution ───────────────────────────────────────────────────────────

_RETRY_PREFIX = (
    "STOP. Do NOT output any Chinese characters. "
    "Begin the Russian translation immediately, without any Chinese text, "
    "markers, or parenthetical references to the source.\n\n"
)
_MAX_RETRIES = 1


def _has_cjk(text: str) -> bool:
    return any(
        0x4E00 <= ord(ch) <= 0x9FFF or 0x3400 <= ord(ch) <= 0x4DBF
        for ch in text
    )


class StageRunner:
    """Выполняет этап пайплайна. Создаётся один раз на этап, run() — для каждой главы."""

    def __init__(self, stage: str) -> None:
        self.stage = stage
        self._cfg = STAGE_LLM_CONFIG[stage]
        options = {**self._cfg.options, "num_predict": self._cfg.num_predict}
        self._handler = LlmHandler(
            system_prompt=self._cfg.system_prompt,
            model=self._cfg.model,
            options=options,
            stream=True,
        )
        self._volume: int = 0
        self._chapter: int = 0

    def _info(self, msg: str) -> None:
        """Записать сообщение в консоль и в лог-файл."""
        print(f"  [{self.stage}] vol: {self._volume} ch: {self._chapter} — {msg}", flush=True)
        logger.info("[%s] том %s гл %s — %s", self.stage, self._volume, self._chapter, msg)

    def _call_chunk(self, req) -> str:
        chunk_sfx = f" чанк {req.index + 1}/{req.total}" if req.total > 1 else ""
        label = f"[{self.stage}] том {self._volume} гл {self._chapter}{chunk_sfx}"

        for attempt in range(_MAX_RETRIES + 1):
            prompt = req.current() if attempt == 0 else _RETRY_PREFIX + req.current()
            result = self._handler(prompt)
            if _has_cjk(result):
                if attempt < _MAX_RETRIES:
                    msg = f"{label} — иероглифы в выводе, ретрай {attempt + 1}/{_MAX_RETRIES}"
                    print(f"\n  ⚠  {msg}", flush=True)
                    logger.warning(msg)
                    continue
                else:
                    msg = f"{label} — WARNING: иероглифы остались после {_MAX_RETRIES} ретраев"
                    print(f"\n  ⚠  {msg}", flush=True)
                    logger.warning(msg)
                # sys.exit(1)

            return result
        return ""  # unreachable

    def run(
        self,
        volume: int,
        chapter: int,
        progress: Progress,
        *,
        preview: bool = False,
        skip_if_done: bool = True,
    ) -> None:
        self._volume = volume
        self._chapter = chapter

        if skip_if_done and progress.is_done(volume, chapter, self.stage):
            self._info("пропуск (уже выполнено)")
            return

        request = self._cfg.make_request(volume, chapter)
        req_len = len(request)
        self._info("запуск…" if req_len == 1 else f"разбивка на {req_len} частей")

        results: list[str] = []
        for req in request:
            if req_len > 1:
                self._info(f"часть {req.index + 1}/{req.total}…")
            results.append(self._call_chunk(req))

        result = "\n\n".join(results)

        if preview:
            print(result)
            self._info("preview, не сохранено")
            return

        out = output_path(self.stage, volume, chapter)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(result, encoding="utf-8")
        self._info(f"готово → {out.relative_to(BASE_DIR)}")

        progress.mark_done(volume, chapter, self.stage)
        progress.save()


# ── Status ────────────────────────────────────────────────────────────────────

def show_status() -> None:
    progress = Progress()
    if not progress.volumes():
        print("Прогресс пуст.")
        return
    header = "  ".join(STAGE_ABBR[s] for s in PIPELINE)
    print(f"{'Гл.':>8}  {header}")
    for vol in progress.volumes():
        print(f"Том {vol}:")
        for ch in progress.chapters(vol):
            done = progress.stages_done(vol, ch)
            marks = "  ".join(
                f"[{STAGE_ABBR[s]}]" if s in done else f" {STAGE_ABBR[s]} " for s in PIPELINE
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
        lo = args.from_ch if args.from_ch is not None else all_ch[0]
        hi = args.to_ch if args.to_ch is not None else all_ch[-1]
        chapters = [c for c in all_ch if lo <= c <= hi]

    progress = Progress()

    # full без --resume перезапускает всё; одиночный этап и full --resume — пропускают готовые
    skip_if_done = args.resume or args.stage != "full"
    if args.retry:
        skip_if_done = False

    def fatal(msg: str, e: Exception) -> None:
        logger.error("%s: %s", msg, e)
        print(e, file=sys.stderr)
        sys.exit(1)

    # Создаём раннеры один раз на этап (запускает Ollama, загружает модель)
    try:
        runners = {stage: StageRunner(stage) for stage in stages}
    except (LlmConnectionError, LlmModelNotFoundError) as e:
        fatal("Ошибка подключения к LLM", e)

    logger.info(
        "=== Запуск: этап(ы)=%s том=%s главы=%s..%s (%d шт) ===",
        "+".join(stages), volume, chapters[0], chapters[-1], len(chapters),
    )
    try:
        for chapter in chapters:
            logger.info("Глава %s том %s — начало", chapter, volume)
            for stage, runner in runners.items():
                logger.info("--- Этап [%s] том %s: начало ---", stage, volume)
                runner.run(volume, chapter, progress,
                           preview=args.preview, skip_if_done=skip_if_done)
                logger.info("Глава %s том %s — конец", chapter, volume)
            logger.info("--- Этап [%s] том %s: конец ---", stage, volume)
    except (LlmConnectionError, LlmModelNotFoundError) as e:
        fatal("Ошибка LLM во время обработки", e)
    except FileNotFoundError as e:
        fatal("Файл не найден", e)
    logger.info("=== Завершено: этап(ы)=%s том=%s ===", "+".join(stages), volume)


if __name__ == "__main__":
    main()
