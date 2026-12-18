"""Golden test: the Codex argv built for every step equals the argv of the pre-refactor engine module."""
from pathlib import Path

import pytest

from gu_pipeline import engine

STEPS = ["translator", "chronicler", "plot_shrink", "pravka", "arbiter", "retropravka", "note_reviewer"]

# Captured from the engine module before the package refactor (model gpt-x, effort medium, cwd /golden/cwd).
GOLDEN = [
    "codex", "exec", "--strict-config", "--json", "-m", "gpt-x", "-s", "read-only", "-C", "/golden/cwd",
    "-c", "model_reasoning_effort=medium",
    "-c", "model_instructions_file=/golden/roles/{step}.md",
    "-c", "include_apps_instructions=false",
    "-c", "include_collaboration_mode_instructions=false",
    "-c", "include_permissions_instructions=false",
    "-c", "include_environment_context=false",
    "-c", "project_doc_max_bytes=0",
    "-c", "memories.use_memories=false",
    "-c", 'web_search="disabled"',
    "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "apply_patch_freeform",
    "--disable", "browser_use", "--disable", "browser_use_external", "--disable", "computer_use",
    "--disable", "goals", "--disable", "plugins", "--disable", "skill_search", "--disable", "sleep_tool",
    "--disable", "tool_suggest", "--disable", "hooks", "--disable", "code_mode_host",
    "--disable", "multi_agent", "--disable", "multi_agent_v2", "--disable", "apps",
]


@pytest.mark.parametrize("step", STEPS)
def test_argv_equals_pre_refactor_argv(step):
    inv = engine.build_invocation(step, Path(f"/golden/roles/{step}.md"), "gpt-x", "medium", "msg", cwd="/golden/cwd", engine="codex")
    assert inv.argv == [a.format(step=step) for a in GOLDEN]
    assert inv.stdin == "msg"


def test_invocation_carries_engine_and_role_file():
    inv = engine.build_invocation("pravka", Path("/golden/roles/pravka.md"), "gpt-x", "medium", "msg", engine="codex")
    assert inv.engine == "codex" and inv.role_file == Path("/golden/roles/pravka.md")
