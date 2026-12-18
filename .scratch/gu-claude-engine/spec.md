# Claude as a second движок

Status: ready-for-agent

## Problem Statement

The pipeline can only translate through Codex: every step is run by `codex exec`, usage limits are read from `codex app-server`, and the replay of an uncommitted unit reads Codex rollout files. The Codex subscription has ended, and the user has decided to translate with Claude (Claude Code CLI on a subscription, Sonnet, effort medium). Codex-specific code sits in the engine, and the runner and config depend on Codex details (rollout replay, effort allow-list), so a second движок cannot be added cleanly.

## Solution

1. Delete the pilot comparison tooling (the `pilot-pack` / `pilot-merge` commands, their module and tests): it is not part of the translation pipeline.
2. Refactor with no change to Codex calls: one `engine` package with private Codex and Claude modules holding only CLI specifics; shared code in the package; the rest of the tool uses the package as its single access point to agents.
3. Move replay off Codex rollouts onto the pipeline's own store, so it works for any движок.
4. Add the private Claude module, driving `claude -p`.
5. Make the limit wait one loop: nap 5 minutes, check, continue when under the thresholds, otherwise nap again.

Each step in `pipeline.toml` names its движок (`engine = "codex" | "claude"`). Model and effort strings are passed to the CLI as written. The config is strict: required keys have no defaults, unknown keys are errors.

## User Stories

1. As the user, I want to set `engine = "claude"` on a step, so that the step is translated by Claude without code changes.
2. As the user, I want `engine` required on every step, so that no step runs on a движок I did not choose.
3. As the user, I want to mix движки across steps, so that I can choose per step.
4. As the user, I want the model string passed to the CLI as written, so that I control pinning (e.g. `claude-sonnet-5-5`) and no alias silently moves.
5. As the user, I want the effort string passed to the CLI as written, so that the tool has no effort policy of its own.
6. As the user, I want a Claude call with an effort level the CLI does not know to fail, so that a typo does not silently run at the default effort.
7. As the user, I want a Claude call to see only the role file as system prompt and the message as input — no tools, settings, MCP servers or CLAUDE.md — so that my Claude Code setup does not influence the translation.
8. As the user, I want Claude calls not to leave sessions in my Claude Code history, so that `claude --resume` stays clean.
9. As the user, I want answer, session id and rough token counts of a Claude call recorded in `usage.jsonl` like Codex calls, so that usage stays visible.
10. As the user, I want the 5-hour threshold key named `limit` and the weekly one `limit_week`, both required, so that the config reads naturally and nothing falls back silently.
11. As the user, I want a config with an unknown key (e.g. the old `limit_5h` or `limit_threshold`) rejected, so that a renamed setting is never silently ignored.
12. As the user, I want anything the tool parses (config, CLI output, limit data) that does not have the expected shape to be an error, so that problems surface instead of being guessed around.
13. As the user, I want the run to check limits before every call, so that a unit is not started above the thresholds.
14. As the user, I want Claude limits taken from the previous call's answer when available, so that the check costs nothing and does not hit the flaky usage endpoint.
15. As the user, I want the usage endpoint asked only when there is no previous call (start of run), so that requests to it stay rare.
16. As the user, I want waiting for a reset to be one simple loop — nap 5 minutes, check, continue or nap again — both before a call and after a usage-limit failure, so that the behaviour is predictable.
17. As the user, I want the usage endpoint asked at most once per 30 minutes of wall-clock time while waiting, so that waiting does not get the endpoint blocked, and a host sleep does not break the timing.
18. As the user, I want unknown limits (the endpoint returned none) treated as "not ok, nap again" with a ledger line, so that the run never proceeds blind and I can see why it waits.
19. As the user, I want the gate to look only at the windows of the движок of the next step, so that a mixed config does not wait on the wrong subscription.
20. As the user, I want a Claude limit-hit answer classified as a usage-limit failure, so that the unit is discarded and redone after the wait like on Codex.
21. As the user, I want Claude network/overload errors classified as network failures, so that the existing retry policy applies.
22. As the user, I want finished steps of an uncommitted unit replayed after a killed run or a limit restart on Claude too, so that I don't pay twice for the same answer.
23. As the user, I want replay matched by a hash of role text and message plus model, effort and unit keys, so that only an identical call is replayed.
24. As the user, I want replayed answers stored locally outside git, so that the repo stays clean.
25. As the user, I want the other replay rules kept (only after the last data commit, not flagged, not a probe, each session once per attempt, not the run's own live answers), so that replay semantics do not change.
26. As the user, I want `--dry-run` to print the Claude command line like it does for Codex, so that I can inspect invocations.
27. As the user, I want Codex calls after the refactor to have exactly the same argv as before, so that the refactor cannot change Codex behaviour although Codex cannot be tested live.
28. As a maintainer, I want all CLI-specific code in two private modules behind one engine API, so that a third движок touches only the engine package.
29. As a maintainer, I want the rest of the tool to mock the engine as one access point, so that runner and arbiter tests do not know which CLI is behind it.

## Implementation Decisions

- **Pilot removal.** Delete the pilot comparison module, the `pilot-pack` and `pilot-merge` subcommands and their tests. The зонд (probe run in the runner) is not part of this and stays.
- **Package layout.** One `engine` package. Shared code: invocation/result/tokens/failure/limits types, the `usage.jsonl` record, timeouts, dry-run printing, the replay hash and answer store, dispatch by движок. Private Codex and Claude modules hold only CLI specifics: argv, output parsing, failure classification, limit reading. Nothing outside the package imports a private module.
- **Shared API.** Build an invocation (step, движок, role file, model, effort, message); the invocation carries its движок and role file path (today the role file is recovered from the Codex argv). Run it → result (text, session id, tokens, failure, duration, exit code). Read the limits of a движок, in "check before a call" or "waiting" mode (see Limits). Compute the replay hash of an invocation; read a stored answer by session id. The runner never branches on движок.
- **Config (strict).** Each step requires `engine`, `model`, `effort`, `role_file`. Top level requires `limit` (5-hour window, replaces `limit_5h`) and `limit_week`. The legacy `limit_threshold` is removed. Unknown keys at the top level or in a step are a config error. The effort allow-list and the "max medium" check are removed; model and effort are opaque strings. The "if quality is poor, change the model, not the effort" policy is kept as a comment in `pipeline.toml` (via the fragment below). Window names in `usage.jsonl` records (`usedPercent: {"5h", "week"}`) do not change.
- **Strict parsing.** Any CLI output, limit payload or config value that does not have the expected shape is an error. There are no fallbacks to guessed values and no text parsing of the human-readable `/usage` report.
- **Claude invocation.** `claude -p` with the message on stdin, `--output-format stream-json --verbose`, `--model <model>`, `--effort <effort>`, `--system-prompt-file <role file>`, `--tools ""`, `--setting-sources ""`, `--strict-mcp-config`, `--no-session-persistence`. `--bare` is not used: it ignores OAuth and needs an API key. `CLAUDE_CODE_EFFORT_LEVEL` and `ANTHROPIC_MODEL` are removed from the child environment, since they override the flags. Verified: with these flags a trivial prompt is ~580 input tokens inside and outside the repo, so no CLAUDE.md is injected; `system`/`init` carries a `session_id` even with `--no-session-persistence`.
- **Claude output.** The answer is the `result` event's `result` text; the session id comes from `system`/`init`. A `result` with `is_error: true` is a failure even when `subtype` is `success`. A warning about an unknown effort level (printed on stderr; the CLI then runs at the default) makes the call a failure of kind `other`.
- **Claude tokens (rough).** input = input + cache creation + cache read; cached = cache read; output = output; reasoning = thinking tokens.
- **Claude failures** are classified in the Claude module, not by the Codex regex (which does not match Claude's texts). "You've hit your … limit · resets …" (session, weekly or a per-model limit) → `usage_limit`; overload/5xx/network → `network`; anything else → `other`.
- **Claude limits.**
  - Every model call's stream-json carries one `rate_limit_event` with `rate_limit_info.unifiedWindows.five_hour` and `.seven_day`, each with `utilization` (0..1, 1% steps) and `resetsAt` (epoch s). Verified on 3 consecutive calls with unchanged status; the docs only promise it on a status change, so its absence is possible.
  - The Claude module caches the last known limits with the wall-clock time they were obtained.
  - Before a call: use the cached value if it came from the previous call's event; otherwise (start of run, or no event on the last call) ask `/usage`.
  - While waiting: use the cache; ask `/usage` only if the cached value is at least 30 minutes old by the wall clock.
  - `/usage`: `claude -p "/usage"` with the same isolation flags and `stream-json`; no model call (cost 0, 0 turns). The data is `usage_report.rate_limits.limits[]` at the top level of the `assistant` event: rows with `kind` `session` (5-hour) and `weekly_all` (week), `percent` and `resets_at` (ISO 8601 UTC). `limits` is `null` when the CLI's request to the usage endpoint fails (the endpoint is rate-limited; reproduced in bursts). `null` means "limits unknown". Any other unexpected shape is an error.
  - Gate input is percent and reset time per window. The window length field of today's limits type is unused and is dropped.
- **Codex module.** Moved as is: argv, `--json` event parsing, `app-server` limit reading (fresh on every read, no cache), failure classification. Rollout reading is deleted.
- **Gate (one loop).** Before a call the runner reads the limits of the step's движок. If both windows are under `limit` / `limit_week`, the call goes ahead. Otherwise, or if the limits are unknown, it prints a ledger line and naps 5 minutes (the existing nap length, measured against the wall clock), then reads again in waiting mode. After a usage-limit failure the unit is discarded as today and the same loop runs; the separate wait-until-reset-plus-margin logic is removed. A malformed limit payload is a hard stop. Known consequence: if Claude refuses while the reported usage is still under the thresholds, the run makes one refused call per nap until the usage catches up.
- **Replay store.** After every successful real call the engine writes `input_hash` = sha256 of the role text (trailing whitespace stripped, as compared today) + NUL + stdin into the `usage.jsonl` record and saves the answer text to a gitignored local directory keyed by session id. Replay finds a candidate record with the same step, `input_hash`, model, effort and unit keys, then reads the stored answer; the other rules are unchanged. Existing records without `input_hash` are never replayed. The `git reset --hard` caveat (dropped units' sessions become replay candidates again) still holds.
- **Auth.** No special handling: the user logs in when needed.
- **Config fragment** for the user to apply to their `pipeline.toml` (top level and every step):

  ```toml
  limit = 98        # percent of the 5-hour window at which the run waits (was limit_5h)
  limit_week = 99.9
  # If quality is poor, change the model, not the effort.

  [steps.translator]  # same three keys in every [steps.*]
  engine = "claude"
  model = "claude-sonnet-5-5"
  effort = "medium"
  ```

## Testing Decisions

- Good tests check external behaviour at a module's boundary: given CLI output, what the module returns; given a config, what is accepted or rejected. They do not assert on internal helpers.
- **Private Codex module**, tested on its own with faked `subprocess`: a golden test that the argv for every step equals the pre-refactor argv; event parsing, limit parsing and failure classification, moved from the existing engine-runner tests. The live `codex debug prompt-input` tests are disabled with a skip marker (no subscription), not deleted.
- **Private Claude module**, tested on its own with faked `subprocess` and fixtures recorded from real CLI output: argv (every isolation flag, model and effort as written, message on stdin, the two env vars removed); stream-json parsing (text, session id, rough tokens, `rate_limit_event`); `is_error` with `subtype: success` as failure; unknown-effort warning as failure; limit-hit texts as `usage_limit`; `/usage` with a populated `limits`, with `limits: null` (unknown), with an unexpected shape (error); the cache: previous call's event used before a call, `/usage` at start of run, `/usage` not asked again within 30 wall-clock minutes while waiting and asked after; dry-run output.
- **Engine package (shared part)**, tested with mocked private modules: dispatch by движок, the `usage.jsonl` record including `input_hash`, the answer store written only on success, the hash ignoring trailing whitespace of the role text.
- **Everything else** mocks the engine package as the single access point, as the existing replay and run-loop tests already do with a fake engine and injected limits. Replay tests move from rollout files to the store. Run-loop tests cover the one-loop gate (under → go; over → nap and recheck; unknown → nap and recheck; after a usage-limit failure → same loop), the gate using the step's движок, the ledger line. Config tests cover required `engine`, `limit`, `limit_week`; unknown keys (`limit_5h`, `limit_threshold`) rejected; no effort check.
- Pre-existing state: before this work, the live Codex tests fail on this machine (the `codex` binary is installed, the subscription is not); the rest of the suite passes.

## Out of Scope

- Running the pipeline on Claude and judging translation quality: the user runs it on a separate branch.
- Rollback or retranslation of volume 4: the user handles it.
- Editing the user's `pipeline.toml`: the user applies the fragment above.
- Live verification of Codex after the refactor (no subscription); covered by the golden argv test only.
- Auth handling (`claude setup-token`, login expiry).
- Per-движок thresholds; one `limit` / `limit_week` pair applies to whichever движок a step uses.
- Gating on per-model weekly limits: the account's `/usage` shows only the session and weekly-all windows; a per-model refusal is still classified as `usage_limit`.
- Exact token normalisation between движки.

## Further Notes

- Work on a new branch `claude-engine` from the current `volume-3` HEAD. Do not touch or commit the user's uncommitted `flags.jsonl`, `usage.jsonl`, `pipeline.toml` or the epub files. Note that the committed `pipeline.toml` will fail the new strict config until the user applies the fragment.
- Order: (1) pilot removal; (2) refactor with no behaviour change, its own commit; (3) replay on the store; (4) Claude module; (5) gate loop and strict config.
- Research with sources: `research-claude-limits.md` (limit mechanisms) and `research-usage-null.md`, both in this directory (why `/usage` returns `null` limits: the CLI's request to the usage endpoint fails, likely rate-limited; env, cwd and idle time ruled out; the human-readable text then shows stale last-known numbers, hence no text parsing).
- The "limit hit" answer shape in `-p` comes from docs, not reproduced; keep the fixture minimal and adjust when a real one is captured.
- The GLOSSARY entry **Движок** covers "model plus the way it is run"; the `engine` key names the way it is run, the model is set alongside it.
