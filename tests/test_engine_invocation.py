import json
import shutil
import subprocess
from pathlib import Path

import pytest

from gu_pipeline import engine
from gu_pipeline.engine import _codex

REPO = Path(__file__).resolve().parent.parent
STEPS = ["переводчик", "правка", "летописец", "сжатие сюжета", "арбитр", "ретроправка", "рецензент примечаний"]
MESSAGE = "Стабильная часть.\n[1] 春秋蝉醒来了。\n[2] Он проснулся — «ты»?\n"
needs_codex = pytest.mark.skipif(shutil.which("codex") is None, reason="codex binary not available")
# Disabled: there is no Codex subscription at the moment, so live `codex debug prompt-input` fails. Not deleted.
live_codex = pytest.mark.skip(reason="no Codex subscription: live `codex debug prompt-input` is disabled")


@pytest.fixture
def role_file(tmp_path):
    def make(step):
        path = tmp_path / f"{len(step)}.md"
        path.write_text(f"ROLE-MARKER for step {step}. Translate faithfully.\n", encoding="utf-8")
        return path
    return make


def build(step, role_file, **kw):
    args = dict(step=step, role_file=role_file(step), model="gpt-x", effort="medium", message=MESSAGE, cwd=REPO, engine="codex")
    args.update(kw)
    return engine.build_invocation(**args)


def flag_values(argv, flag):
    return [argv[i + 1] for i, a in enumerate(argv) if a == flag]


# --- argv (flags that prompt-input does not take) ---

def test_argv_carries_fixed_flags_and_stdin_message(role_file):
    inv = build("переводчик", role_file)
    assert inv.argv[:2] == ["codex", "exec"]
    assert flag_values(inv.argv, "-s") == ["read-only"]
    assert flag_values(inv.argv, "-m") == ["gpt-x"]
    assert "--json" in inv.argv
    assert "--ephemeral" not in inv.argv
    assert inv.stdin == MESSAGE
    assert MESSAGE not in inv.argv


def test_argv_carries_config_overrides(role_file):
    inv = build("правка", role_file, effort="low")
    cs = flag_values(inv.argv, "-c")
    assert "model_reasoning_effort=low" in cs
    assert any(c.startswith("model_instructions_file=") and "ROLE" not in c for c in cs)
    for required in ["include_environment_context=false", "project_doc_max_bytes=0",
                     "memories.use_memories=false", 'web_search="disabled"']:
        assert required in cs
    assert any(c.startswith("include_") and c.endswith("_instructions=false") for c in cs)
    disabled = flag_values(inv.argv, "--disable")
    for feature in ["shell_tool", "unified_exec", "browser_use", "computer_use", "goals",
                    "plugins", "skill_search", "sleep_tool", "tool_suggest", "hooks"]:
        assert feature in disabled


@pytest.mark.parametrize("effort", ["high", "xhigh", "ultra"])
def test_effort_is_passed_as_written(role_file, effort):
    assert f"model_reasoning_effort={effort}" in flag_values(build("переводчик", role_file, effort=effort).argv, "-c")


# --- rendered model-visible input ---

def render(argv):
    out = subprocess.run(argv, cwd=REPO, capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def tool_names(items):
    return [t.get("name") for i in items if i.get("type") == "additional_tools"
            for ns in i["tools"] for t in ns.get("tools", [ns])]


@needs_codex
@live_codex
@pytest.mark.parametrize("step", STEPS)
def test_rendered_input_is_stripped(step, role_file):
    inv = build(step, role_file)
    items = render(_codex.prompt_input_argv(inv))
    text = json.dumps(items, ensure_ascii=False)
    assert f"ROLE-MARKER for step {step}" in text
    assert "Write code and doocumentation in English" not in text  # CLAUDE.md content
    assert "# AGENTS.md" not in text and "<INSTRUCTIONS>" not in text
    assert "<environment_context>" not in text
    assert "<memor" not in text.lower()
    users = [c["text"] for i in items if i.get("role") == "user" for c in i["content"]]
    assert users == [MESSAGE]  # nothing injected next to the message (no AGENTS.md, memories)


PLAIN = ["codex", "debug", "prompt-input"]
REMOVED_BY_DISABLES = {"sleep"}  # exposed by default, removed by the --disable list


@needs_codex
@live_codex
def test_disables_remove_tools(role_file):
    plain = tool_names(render([*PLAIN, "-c", f"model_instructions_file={role_file('x')}", MESSAGE]))
    stripped = tool_names(render(_codex.prompt_input_argv(build("переводчик", role_file))))
    assert REMOVED_BY_DISABLES <= set(plain)  # positive control: the tool is there without disables
    assert not REMOVED_BY_DISABLES & set(stripped)
    assert not [n for n in stripped if n in ("shell", "exec_command", "apply_patch", "browser_use")]


@needs_codex
@live_codex
@pytest.mark.xfail(strict=True, reason="known gap, codex 0.174.0: exec/wait/request_user_input*/collaboration.* "
                                       "tools stay exposed with every known --disable (see the comment in gu_pipeline/engine/_codex.py)")
def test_rendered_input_exposes_no_tools(role_file):
    assert tool_names(render(_codex.prompt_input_argv(build("переводчик", role_file)))) == []
