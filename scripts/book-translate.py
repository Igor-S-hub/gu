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
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from llm import LlmConnectionError, LlmHandler  # noqa: E402

STAGES = ["draft", "edit", "verify", "literary", "proofread", "full"]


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

    # ── Режим ─────────────────────────────────────────────────────────────────
    p.add_argument(
        "--stage", choices=STAGES, metavar="STAGE",
        help=f"Этап для запуска: {{{', '.join(STAGES)}}}",
    )

    # ── Цель: одна глава (позиционные) ────────────────────────────────────────
    p.add_argument("volume", type=int, nargs="?", metavar="VOLUME",
                   help="Номер тома")
    p.add_argument("chapter", type=int, nargs="?", metavar="CHAPTER",
                   help="Номер главы")

    # ── Цель: пакетный режим ──────────────────────────────────────────────────
    p.add_argument(
        "--volume", dest="vol_batch", type=int, metavar="VOLUME",
        help="Пакетный режим: обработать весь том",
    )
    p.add_argument(
        "--from", dest="from_ch", type=int, default=None, metavar="N",
        help="Начать с главы N (только с --volume)",
    )
    p.add_argument(
        "--to", dest="to_ch", type=int, default=None, metavar="N",
        help="Закончить на главе N (только с --volume)",
    )

    # ── Поведение ─────────────────────────────────────────────────────────────
    p.add_argument(
        "--resume", action="store_true",
        help="Продолжить с первого незавершённого шага (только --stage full)",
    )
    p.add_argument(
        "--retry", action="store_true",
        help="Повторить этап, даже если уже выполнен",
    )
    p.add_argument(
        "--preview", action="store_true",
        help="Показать результат, не сохранять (только одна глава)",
    )

    # ── Утилиты ───────────────────────────────────────────────────────────────
    p.add_argument(
        "--status", action="store_true",
        help="Показать прогресс по всем этапам и выйти",
    )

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
    p = parser()
    args = p.parse_args()
    validate(args, p)

    if args.status:
        # TODO: show_status()
        return

    # TODO: dispatch to stage runners
    # Each runner will build an LlmHandler configured for its stage, e.g.:
    #
    #   handler = LlmHandler(
    #       system_prompt=DRAFT_SYSTEM_PROMPT,
    #       model="qwen2.5:32b",
    #       options={"temperature": 0.3},
    #       stream=True,
    #   )
    #   result = handler(user_prompt)
    raise NotImplementedError(f"Stage '{args.stage}' is not implemented yet.")


if __name__ == "__main__":
    main()
