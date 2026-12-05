import pytest

from gu_pipeline import config, mechanics
from gu_pipeline.mirror import ParsedChapter


def parsed(paras, notes=(), title="Ёлка"):
    return ParsedChapter(1, title, list(paras), list(notes), [], [])


def test_render_md_title_numbers_yo_and_footnotes():
    c = parsed([(2, "Второй абзац[^7] ещё."), (1, "Первый, всё[^3].")],
               notes=[(3, "Три."), (7, "Семь."), (9, "Сирота.")])
    assert mechanics.render_md(5, c) == (
        "## Глава 5. Елка\n\nПервый, все[^1].\n\nВторой абзац[^2] еще.\n\n[^1]: Три.\n\n[^2]: Семь.\n")


def test_orphan_mark_is_removed():
    assert "[^" not in mechanics.render_md(1, parsed([(1, "Текст[^4].")]))


def write_cfg(tmp_path, role=True, style=True, effort="medium"):
    (tmp_path / "pipeline.toml").write_text(
        f'batch_hanzi = 3000\nstyle = "style.md"\n[steps.translator]\nmodel = "m"\n'
        f'effort = "{effort}"\nrole_file = "roles/t.md"\n'
        f'[steps.pravka]\nmodel = "m"\neffort = "low"\nrole_file = "roles/t.md"\n', encoding="utf-8")
    (tmp_path / "roles").mkdir(exist_ok=True)
    if role:
        (tmp_path / "roles/t.md").write_text("role")
    if style:
        (tmp_path / "style.md").write_text("style")
    return tmp_path / "pipeline.toml"


def test_load_resolves_paths_relative_to_config(tmp_path):
    cfg = config.load(write_cfg(tmp_path))
    assert cfg.batch_hanzi == 3000
    assert cfg.steps["translator"].role_file == tmp_path / "roles/t.md"
    assert cfg.style == tmp_path / "style.md"


def test_missing_role_or_style_is_a_startup_error(tmp_path):
    with pytest.raises(config.ConfigError, match="role file"):
        config.load(write_cfg(tmp_path, role=False))
    cfg = write_cfg(tmp_path)
    (tmp_path / "style.md").unlink()
    with pytest.raises(config.ConfigError, match="style"):
        config.load(cfg)


def test_effort_above_medium_rejected(tmp_path):
    with pytest.raises(ValueError):
        config.load(write_cfg(tmp_path, effort="high"))


def test_yo_removed_everywhere_and_orphan_definition_dropped():
    out = mechanics.render_md(1, parsed([(1, "Ёж[^2].")], title="Всё", notes=[(2, "Ещё."), (5, "Сирота.")]))
    assert "ё" not in out.lower() and "Сирота" not in out
    assert out.endswith("[^1]: Еще.\n")
