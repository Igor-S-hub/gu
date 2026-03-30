"""Тесты парсера аргументов book-translate.py."""

import importlib.util
from pathlib import Path

import pytest

# Загружаем модуль с дефисом в имени
_spec = importlib.util.spec_from_file_location(
    "book_translate",
    Path(__file__).parent.parent / "scripts" / "book-translate.py",
)
bt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bt)


def parse(argv: list[str]):
    """Только парсинг, без валидации."""
    return bt.parser().parse_args(argv)


def check(argv: list[str]):
    """Парсинг + валидация; возвращает args или бросает SystemExit."""
    p = bt.parser()
    args = p.parse_args(argv)
    bt.validate(args, p)
    return args


# ── Парсинг ────────────────────────────────────────────────────────────────────

class TestParser:
    def test_stage_draft_single_chapter(self):
        args = parse(["--stage", "draft", "1", "5"])
        assert args.stage == "draft"
        assert args.volume == 1
        assert args.chapter == 5

    def test_stage_full_single_chapter(self):
        args = parse(["--stage", "full", "1", "5"])
        assert args.stage == "full"
        assert args.volume == 1
        assert args.chapter == 5

    def test_stage_batch_volume(self):
        args = parse(["--stage", "draft", "--volume", "2"])
        assert args.vol_batch == 2
        assert args.volume is None
        assert args.chapter is None

    def test_from_to_parsed(self):
        args = parse(["--stage", "full", "--volume", "1", "--from", "10", "--to", "50"])
        assert args.from_ch == 10
        assert args.to_ch == 50

    def test_from_default_is_none(self):
        args = parse(["--stage", "draft", "--volume", "1"])
        assert args.from_ch is None
        assert args.to_ch is None

    def test_resume_flag(self):
        args = parse(["--stage", "full", "1", "5", "--resume"])
        assert args.resume is True

    def test_retry_flag(self):
        args = parse(["--stage", "draft", "1", "5", "--retry"])
        assert args.retry is True

    def test_preview_flag(self):
        args = parse(["--stage", "draft", "1", "5", "--preview"])
        assert args.preview is True

    def test_status_flag(self):
        args = parse(["--status"])
        assert args.status is True

    def test_all_stages_accepted(self):
        for stage in bt.STAGES:
            args = parse(["--stage", stage, "1", "1"])
            assert args.stage == stage

    def test_unknown_stage_rejected(self):
        with pytest.raises(SystemExit):
            parse(["--stage", "typo", "1", "5"])


# ── Валидация: корректные случаи ───────────────────────────────────────────────

class TestValidateOk:
    def test_single_chapter(self):
        args = check(["--stage", "draft", "1", "5"])
        assert args.stage == "draft"

    def test_full_with_resume(self):
        args = check(["--stage", "full", "1", "5", "--resume"])
        assert args.resume is True

    def test_batch_mode(self):
        args = check(["--stage", "draft", "--volume", "1"])
        assert args.vol_batch == 1

    def test_batch_with_from_to(self):
        check(["--stage", "full", "--volume", "1", "--from", "5", "--to", "20"])

    def test_status_alone(self):
        check(["--status"])

    def test_preview_single(self):
        check(["--stage", "draft", "1", "5", "--preview"])


# ── Валидация: ошибочные случаи ────────────────────────────────────────────────

class TestValidateErrors:
    def test_no_args(self):
        with pytest.raises(SystemExit):
            check([])

    def test_missing_stage(self):
        with pytest.raises(SystemExit):
            check(["1", "5"])

    def test_missing_target(self):
        with pytest.raises(SystemExit):
            check(["--stage", "draft"])

    def test_chapter_and_volume_conflict(self):
        with pytest.raises(SystemExit):
            check(["--stage", "draft", "1", "5", "--volume", "1"])

    def test_from_without_volume(self):
        with pytest.raises(SystemExit):
            check(["--stage", "draft", "1", "5", "--from", "10"])

    def test_to_without_volume(self):
        with pytest.raises(SystemExit):
            check(["--stage", "draft", "1", "5", "--to", "10"])

    def test_preview_with_batch(self):
        with pytest.raises(SystemExit):
            check(["--stage", "draft", "--volume", "1", "--preview"])

    def test_resume_and_retry_conflict(self):
        with pytest.raises(SystemExit):
            check(["--stage", "full", "1", "5", "--resume", "--retry"])

    def test_resume_without_full(self):
        for stage in bt.STAGES:
            if stage == "full":
                continue
            with pytest.raises(SystemExit):
                check(["--stage", stage, "1", "5", "--resume"])

    def test_only_volume_missing_chapter(self):
        """Том без главы и без --volume → ошибка."""
        with pytest.raises(SystemExit):
            check(["--stage", "draft", "1"])

    def test_resume_with_from_fails(self):
        with pytest.raises(SystemExit):
            check(["--stage", "full", "--volume", "1", "--resume", "--from", "5"])
