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


def write_cfg(tmp_path, role=True, style=True, effort="medium", optouts="card = false\narbiter = false\n",
              top="limit = 98\nlimit_week = 99.9\n", engine="codex", step_extra=""):
    (tmp_path / "pipeline.toml").write_text(
        f'batch_hanzi = 3000\nstyle = "style.md"\n{top}{optouts}[steps.translator]\n{step_extra}'
        f'model = "m"\neffort = "{effort}"\nrole_file = "roles/t.md"\n'
        + (f'engine = "{engine}"\n' if engine else "") +
        '[steps.pravka]\nengine = "codex"\nmodel = "m"\neffort = "low"\nrole_file = "roles/t.md"\n', encoding="utf-8")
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


def test_any_effort_string_is_accepted_as_written(tmp_path):
    assert config.load(write_cfg(tmp_path, effort="ultra-max")).steps["translator"].effort == "ultra-max"


def test_both_engines_are_accepted_and_kept_per_step(tmp_path):
    assert config.load(write_cfg(tmp_path, engine="claude")).steps["translator"].engine == "claude"
    assert config.load(write_cfg(tmp_path)).steps["pravka"].engine == "codex"


def test_unknown_engine_is_a_config_error(tmp_path):
    with pytest.raises(config.ConfigError, match="gemini"):
        config.load(write_cfg(tmp_path, engine="gemini"))


def test_step_missing_engine_is_a_config_error_naming_the_key(tmp_path):
    with pytest.raises(config.ConfigError, match="engine"):
        config.load(write_cfg(tmp_path, engine=None))


@pytest.mark.parametrize("key", ["limit", "limit_week"])
def test_missing_threshold_is_a_config_error_naming_the_key(tmp_path, key):
    top = {"limit": "limit_week = 99.9\n", "limit_week": "limit = 98\n"}[key]
    with pytest.raises(config.ConfigError, match=key):
        config.load(write_cfg(tmp_path, top=top))


def test_thresholds_are_read(tmp_path):
    cfg = config.load(write_cfg(tmp_path))
    assert (cfg.limit, cfg.limit_week) == (98, 99.9)
    assert cfg.limit_thresholds == {"5h": 98, "week": 99.9}


@pytest.mark.parametrize("old", ["limit_5h = 80\n", "limit_threshold = 80\n", "limt = 1\n"])
def test_unknown_top_level_key_is_a_config_error_naming_it(tmp_path, old):
    with pytest.raises(config.ConfigError, match=old.split()[0]):
        config.load(write_cfg(tmp_path, top="limit = 98\nlimit_week = 99.9\n" + old))


def test_unknown_step_key_is_a_config_error_naming_it(tmp_path):
    with pytest.raises(config.ConfigError, match="temperature"):
        config.load(write_cfg(tmp_path, step_extra="temperature = 1\n"))


@pytest.mark.parametrize("top", ["limit = \"98\"\nlimit_week = 99.9\n", "limit = true\nlimit_week = 99.9\n",
                                 "limit = 98\nlimit_week = [1]\n"])
def test_numeric_values_must_be_numbers(tmp_path, top):
    with pytest.raises(config.ConfigError, match="limit"):
        config.load(write_cfg(tmp_path, top=top))


def test_integer_key_rejects_float_and_bool_and_string(tmp_path):
    for bad in ("2.5", "true", '"5"'):
        with pytest.raises(config.ConfigError, match="core_size"):
            config.load(write_cfg(tmp_path, top=f"limit = 98\nlimit_week = 99.9\ncore_size = {bad}\n"))


def test_limit_accepts_int_and_float(tmp_path):
    assert config.load(write_cfg(tmp_path, top="limit = 98\nlimit_week = 99.5\n")).limit == 98.0


@pytest.mark.parametrize("flag", ["term_check", "note_review", "card", "arbiter"])
@pytest.mark.parametrize("bad", ['"no"', "0", "[1]"])
def test_boolean_flags_must_be_booleans(tmp_path, flag, bad):
    with pytest.raises(config.ConfigError, match=flag):
        config.load(write_cfg(tmp_path, top=f"limit = 98\nlimit_week = 99.9\n{flag} = {bad}\n", optouts=""))


def test_unknown_step_name_is_a_config_error_naming_it(tmp_path):
    path = write_cfg(tmp_path)
    path.write_text(path.read_text() + '[steps.note_reviewr]\nengine = "codex"\nmodel = "m"\neffort = "low"\n'
                    'role_file = "roles/t.md"\n')
    with pytest.raises(config.ConfigError, match="note_reviewr"):
        config.load(path)


def test_steps_and_each_step_must_be_tables(tmp_path):
    path = write_cfg(tmp_path)
    path.write_text(path.read_text().replace("[steps.pravka]", "[steps]\npravka = 3\n[steps.x]", 1)
                    .split("[steps.x]")[0])
    with pytest.raises(config.ConfigError, match="pravka"):
        config.load(path)
    path.write_text('batch_hanzi = 1\nstyle = "style.md"\nlimit = 1\nlimit_week = 1\nsteps = 5\n')
    with pytest.raises(config.ConfigError, match="steps"):
        config.load(path)


@pytest.mark.parametrize("key", ["engine", "model", "effort", "role_file"])
@pytest.mark.parametrize("bad", ['""', "3", "[1]"])
def test_step_values_must_be_non_empty_strings(tmp_path, key, bad):
    path = write_cfg(tmp_path)
    lines = [f"{key} = {bad}" if l.startswith(key + " =") else l for l in path.read_text().split("\n")]
    path.write_text("\n".join(lines))
    with pytest.raises(config.ConfigError, match=key):
        config.load(path)


def test_all_unknown_top_level_keys_are_reported(tmp_path):
    with pytest.raises(config.ConfigError, match="limit_5h.*limit_threshold"):
        config.load(write_cfg(tmp_path, top="limit = 98\nlimit_week = 99.9\nlimit_5h = 1\nlimit_threshold = 2\n"))


def test_yo_removed_everywhere_and_orphan_definition_dropped():
    out = mechanics.render_md(1, parsed([(1, "Ёж[^2].")], title="Всё", notes=[(2, "Ещё."), (5, "Сирота.")]))
    assert "ё" not in out.lower() and "Сирота" not in out
    assert out.endswith("[^1]: Еще.\n")


def card_cfg(tmp_path, extra="", steps=("chronicler", "plot_shrink")):
    optouts = ("" if "chronicler" in steps else "card = false\n") + ("" if "arbiter" in steps else "arbiter = false\n")
    path = write_cfg(tmp_path, optouts=optouts)
    body = "".join(f'[steps.{s}]\nengine = "codex"\nmodel = "m"\neffort = "low"\nrole_file = "roles/t.md"\n' for s in steps)
    path.write_text(extra + path.read_text(encoding="utf-8") + body, encoding="utf-8")
    return path


def test_plot_limit_defaults_to_1500_and_is_configurable(tmp_path):
    cfg = config.load(card_cfg(tmp_path))
    assert cfg.plot_limit_tokens == 1500 and cfg.card_enabled
    other = tmp_path / "other"
    other.mkdir()
    assert config.load(card_cfg(other, extra="plot_limit_tokens = 900\n")).plot_limit_tokens == 900


def test_card_is_off_only_with_an_explicit_opt_out(tmp_path):
    assert not config.load(write_cfg(tmp_path)).card_enabled


def test_missing_chronicler_or_arbiter_is_a_startup_error_unless_opted_out(tmp_path):
    with pytest.raises(config.ConfigError, match="chronicler"):
        config.load(write_cfg(tmp_path, optouts="arbiter = false\n"))
    other = tmp_path / "o"
    other.mkdir()
    with pytest.raises(config.ConfigError, match="arbiter"):
        config.load(write_cfg(other, optouts="card = false\n"))


def test_chronicler_without_plot_shrink_step_is_a_config_error(tmp_path):
    with pytest.raises(config.ConfigError, match="plot_shrink"):
        config.load(card_cfg(tmp_path, steps=("chronicler",)))


def test_config_remembers_the_file_it_was_loaded_from(tmp_path):
    path = write_cfg(tmp_path)
    assert config.load(path).source == path
