"""Пути к файлам проекта перевода «蛊真人»."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

ORIGINAL_DIR = BASE_DIR / "original"
TRANSLATED_DIR = BASE_DIR / "translated"
STAGES_DIR = BASE_DIR / "stages"
GLOSSARY_PATH = BASE_DIR / "glossary.md"


def original_path(volume: int, chapter: int) -> Path:
    """original/volume {v}/{ch}.md"""
    return ORIGINAL_DIR / f"volume {volume}" / f"{chapter}.md"


def stage_path(stage: str, volume: int, chapter: int) -> Path:
    """stages/{stage}/volume {v}/{ch}.md — промежуточный результат этапа."""
    return STAGES_DIR / stage / f"volume {volume}" / f"{chapter}.md"


def final_path(volume: int, chapter: int) -> Path:
    """translated/volume {v}/{ch}.md — финальный перевод."""
    return TRANSLATED_DIR / f"volume {volume}" / f"{chapter}.md"


def load_glossary() -> str:
    """Загрузить глоссарий из glossary.md."""
    if GLOSSARY_PATH.exists():
        return GLOSSARY_PATH.read_text(encoding="utf-8")
    return ""


def list_original_chapters(volume: int) -> list[int]:
    """Список номеров глав, доступных в original/volume {v}/."""
    vol_dir = ORIGINAL_DIR / f"volume {volume}"
    if not vol_dir.exists():
        raise FileNotFoundError(f"Том не найден: {vol_dir}")
    return sorted(int(p.stem) for p in vol_dir.glob("*.md") if p.stem.isdigit())


def read_input(path: Path) -> str:
    """Прочитать входной файл; понятная ошибка если не найден."""
    if not path.exists():
        raise FileNotFoundError(
            f"Входной файл не найден: {path}\n"
            f"Убедитесь, что предыдущий этап выполнен."
        )
    return path.read_text(encoding="utf-8")
