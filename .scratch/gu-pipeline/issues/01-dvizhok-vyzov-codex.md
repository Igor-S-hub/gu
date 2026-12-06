# 01: Движок: Codex invocation

**What to build:** the Engine module, the only place that talks to `codex exec`. Given a step, a role file, a model, an effort and a user message, it builds the invocation, runs it with the message on stdin and returns the answer text, `session_id` and token counts (input, cached, output, reasoning). It classifies failures as network/5xx, usage limit or other, and appends one record per call to `usage.jsonl`. A `--dry-run` mode prints the invocation instead of running it. See spec: Engine, Invocation contract, Testing Decisions.

**Blocked by:** None (can start immediately)

**Status:** ready-for-human

- [x] The invocation carries every flag from the spec's Invocation contract: `-m`, `model_reasoning_effort`, `model_instructions_file`, `-s read-only`, the `--disable` list, `include_*_instructions=false`, `include_environment_context=false`, `project_doc_max_bytes=0`, `memories.use_memories=false`, `web_search="disabled"`, `--json`. It does not use `--ephemeral`.
- [x] Effort above medium is rejected.
- [ ] (known gap: the "no tools" assertion is xfail, see Answer) A pytest test renders the invocation for every step role through `codex debug prompt-input`, with the same `-c`/`--disable` overrides. It asserts that the role text is present, that no tools are exposed (positive control: without the disables an `exec` tool appears), that there is no environment context, no CLAUDE.md/AGENTS.md content and no memories, and that the message is present verbatim. The test is skipped when no `codex` binary is available.
- [x] Argv assertions cover the flags that `prompt-input` does not take: `-s read-only`, `-m`, `--json`, no `--ephemeral`, message on stdin.
- [x] The `--json` event stream is parsed into the answer text, `session_id` and token counts. The observed event shape is recorded in a comment in the module.
- [x] Failures are classified into network/5xx, "usage limit" (with the reset time when present) and other, and returned to the caller. The Engine does not retry anything itself.
- [x] Each call appends to `usage.jsonl`: step, model, effort, token counts, duration, exit code, `session_id`.
- [x] A manual smoke call on a short message returns text and a populated `usage.jsonl` record.
- [x] Check `--strict-config` and `--ignore-user-config` (spec, Further Notes); adopt them if they don't break authentication or the project config.

## Answer

Engine and effort rule are in `gu_pipeline/engine.py` and `gu_pipeline/config.py` (`check_effort`); tests in `tests/test_engine_invocation.py` (pytest; `pip install -e .[test]`). The `--json` event shape is in a comment in `engine.py`.
- `build_invocation` / `prompt_input_argv` / `run(inv, usage_path, dry_run)` return `Result(text, session_id, tokens, failure)`; failures are `network`, `usage_limit` (with `reset_at` text) or `other`, no retries. Each call appends to `usage.jsonl`.
- `--strict-config` adopted (it caught bad keys); `--ignore-user-config` rejected (drops the global config, input grew to ~16K tokens). Smoke call: 4364 input tokens, record written.
- Known gap (why the status is ready-for-human): in codex 0.174.0 the model still sees `exec`, `wait`, `request_user_input*` and `collaboration.*` tools whatever is disabled; the spec's `--disable` names were stale and the real ones are used (spec updated). `test_rendered_input_exposes_no_tools` is `xfail(strict=True)`: it will start failing the suite when a switch is found, and then the xfail mark must go. `test_disables_remove_tools` passes now (the `sleep` tool is present without the disables and absent with them; no shell/apply_patch/browser tools). The other rendered-input assertions (role text, no environment context, no CLAUDE.md/AGENTS.md, no memories, message verbatim) pass for all 7 steps. Fixture-stream unit tests cover event parsing, failure classification, `usage.jsonl`, timeout (classified as network) and `--dry-run` in `tests/test_engine_runner.py`.
