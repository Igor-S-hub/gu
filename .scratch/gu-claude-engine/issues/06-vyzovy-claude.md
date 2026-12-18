# 06: Claude calls via the private Claude module

**What to build:** a step with `engine = "claude"` is run by an isolated `claude -p`: message on stdin, `--output-format stream-json --verbose`, `--model` and `--effort` as written, `--system-prompt-file <role>`, `--tools ""`, `--setting-sources ""`, `--strict-mcp-config`, `--no-session-persistence`; `CLAUDE_CODE_EFFORT_LEVEL` and `ANTHROPIC_MODEL` removed from the child environment. The answer, session id and rough token counts land in `Result` and `usage.jsonl`; failures are classified in the Claude module; `--dry-run` prints the command; replay works through the store. See spec: Claude invocation, Claude output, Claude tokens, Claude failures.

**Blocked by:** 02, 03, 04

**Status:** resolved

- [x] Argv carries every isolation flag; model and effort are passed as written; the two env vars are absent in the child environment.
- [x] Stream-json is parsed: answer from the `result` event, session id from `system`/`init`, tokens mapped roughly (input = input + cache creation + cache read; cached = cache read; reasoning = thinking tokens).
- [x] `is_error: true` with `subtype: success` is a failure.
- [x] A stderr warning about an unknown effort level makes the call a failure of kind `other`.
- [x] "You've hit your … limit · resets …" (session, weekly, per-model) → `usage_limit`; overload/5xx/network → `network`; anything else → `other`.
- [x] Output that does not have the expected shape is a failure, not a guessed answer.
- [x] `--dry-run` prints the Claude command line.
- [x] Tests use fixtures recorded from real CLI output with faked `subprocess`.
