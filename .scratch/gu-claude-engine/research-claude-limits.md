# Claude Code CLI: reading subscription usage limits without a model call

Environment: `claude` 2.1.352, claude.ai OAuth login (`claude auth status` -> `authMethod: claude.ai`, `subscriptionType: pro`).
Docs base: https://code.claude.com/docs/en/ (pages fetched as `.md`).

## Summary

The mechanism for a no-model-call check is the built-in `/usage` slash command sent as the prompt in `-p` mode.
It is handled locally and costs zero tokens. In `stream-json` it returns a structured `usage_report` with percent and reset time for the session (5h) and weekly windows.

## Mechanisms

### 1. `claude -p "/usage" --output-format stream-json --verbose ...` (RECOMMENDED)
- Gives: `usage_report.rate_limits.limits[]` with `kind` (`session`, `weekly_all`, possibly `weekly_scoped`), `group`, `percent` (0-100), `resets_at` (ISO 8601 UTC string), `scope`, `severity` (`normal`/`warning`/`critical`), `is_active`. Also `extra_usage` (usage credits) and a human-readable text in `result`.
- Model call: NO. Observed: `total_cost_usd: 0`, `num_turns: 0`, `duration_api_ms: 0`, `modelUsage: {}`, assistant message with `model: "<synthetic>"`, all token counts 0. The run took about 4.5 s wall time.
- Verified locally with `--tools "" --setting-sources "" --strict-mcp-config --no-session-persistence` and also with `--model claude-sonnet-5-5 --effort medium`. Exit code 0, `result.subtype: success`, `is_error: false`.
- Observed output (JSON line of type `assistant`, key `usage_report`):
  `{"rate_limits":{"limits":[{"kind":"session","group":"session","percent":31,"resets_at":"2026-12-18T15:30:00+00:00","scope":null,"severity":"normal","is_active":true},{"kind":"weekly_all","group":"weekly","percent":31,"resets_at":"2026-12-20T14:00:00+00:00",...,"is_active":false}],"extra_usage":{"is_enabled":false,...}},"session":{...zeros...}}`
  Text form in `result`: `Current session: 31% used · 3h 28m of 5h · resets Dec 18, 3:30pm (Europe/Lisbon)` and `Current week (all models): 31% used · day 5 of 7 · resets Dec 20, 2pm (Europe/Lisbon)`.
- Caveats:
  - `usage_report` is documented as EXPERIMENTAL (shape may change): https://code.claude.com/docs/en/agent-sdk/typescript.md, section `SDKUsageReport` (Agent SDK v0.3.273+). The `result` text is the fallback, but it is localized and timezone-formatted, so parse `usage_report`.
  - `rate_limits` can be `null` (e.g. OAuth token lacks `user:profile` scope) and `limits` can be `null` or empty. Treat that as "unknown", not "ok".
  - `/usage` makes a network request to a usage endpoint. Docs (costs.md) say that when this endpoint is rate-limited, it shows `rate limited until <time>` or `Showing last-known usage` (bars cached on the machine for up to 60 minutes). So do not poll tightly. Check once per call, or cache for 1-5 min.
  - Reports `percent` as an integer 0-100 (coarse), while `rate_limit_event.utilization` is 0..1 float.
  - Stdin: without `</dev/null` or piped stdin, claude waits 3 s ("no stdin data received in 3s"). Pass `stdin=DEVNULL` or the prompt on stdin.
  - Output prints a stderr/stdout warning when the login is about to expire (see "Auth expiry" below).
- Sources: command run above; https://code.claude.com/docs/en/costs.md ("Using the /usage command"); https://code.claude.com/docs/en/agent-sdk/typescript.md (`SDKUsageReport`, `SDKLocalCommandOutputMessage`: "When you send a command such as /context or /usage as a prompt, its output arrives as an SDKAssistantMessage").

### 2. `rate_limit_event` in stream-json (already known)
- Gives: `status` (`allowed` | `allowed_warning` | `rejected`), `resetsAt` (epoch s), `utilization` (0..1), plus `errorCode: "credits_required"` etc. Python SDK `RateLimitInfo` also has `rate_limit_type` (`five_hour`, `seven_day`, `seven_day_opus`, `seven_day_sonnet`, `overage`), `overage_status`, `raw`.
- Model call: YES, only emitted as part of a real request.
- Semantics (docs): Python SDK: "Emitted when rate limit status changes, for example from allowed to allowed_warning"; TS SDK: "Emitted when the session encounters a rate limit". So it is NOT guaranteed on every call. Not verified locally (would need a model call). The user's observed `unifiedWindows.five_hour/seven_day` shape is in the raw CLI dict and is not documented, so it is subject to change.
- `rejected` means the limit was hit: back off until `resets_at`. `allowed_warning` means approaching the limit (the CLI warns e.g. "You've used 85% of your session limit · resets 3:45pm").
- Sources: https://code.claude.com/docs/en/agent-sdk/python.md (`RateLimitEvent`, `RateLimitInfo`); https://code.claude.com/docs/en/agent-sdk/typescript.md (`SDKRateLimitEvent`).
- Use: a post-call safety net and a sanity check, not a pre-call gate.

### 3. Status line `rate_limits` input (stdin JSON to the statusline script)
- Gives: `rate_limits.five_hour.{used_percentage (0-100), resets_at (epoch s)}`, same for `seven_day`. Only for Pro/Max/Ultra, only after the first API response in the session, each window may be absent, a window is dropped after its `resets_at` passes.
- Model call: needs one already made (the data comes from API response headers), and the statusline runs in interactive sessions. It is not applicable to `-p`. Source: https://code.claude.com/docs/en/statusline.md ("Rate limit usage", field table).
- A statusline script could write the values to a file that the pipeline reads (stale-prone, needs an interactive session). Not recommended.

### 4. Agent SDK (TS/Python)
- No dedicated usage/rate-limit query method. TS `Query` has `accountInfo()`, `getContextUsage()` (context window, not plan limits; uses token-counting API requests), `interrupt()`, etc. Python `ClaudeSDKClient.get_context_usage()` is the same. No `get_usage`/`rateLimits` method found in either reference.
- The SDK way to get the plan limits is the same as #1: send `/usage` as a prompt and read `usage_report` on the resulting `SDKAssistantMessage` (SDK v0.3.273+).
- Sources: https://code.claude.com/docs/en/agent-sdk/typescript.md, https://code.claude.com/docs/en/agent-sdk/python.md.

### 5. Other CLI commands (no usage data)
- `claude --help` top-level has no usage flag. Subcommands: `auth` (`login`, `logout`, `status`), `doctor` (health check, interactive). `claude usage` / `claude status` are NOT subcommands: they fall through to the default command and start a prompt (so do not run them).
- `claude auth status` (local, no model call, exit 0 if logged in, 1 if not) prints JSON: `loggedIn`, `authMethod`, `subscriptionType`, `loginExpiresAt`, etc. NO usage limits. Useful as a pre-flight auth check. Source: command run; https://code.claude.com/docs/en/cli-reference.md.
- Credential files not read (not needed).

## Behaviour when the limit is hit in `-p`

From docs (not reproduced locally, since that would need an exhausted account):
- Message text: `You've hit your session limit · resets 3:45pm`, `You've hit your weekly limit · resets Mon 12:00am`, `You've hit your Opus limit ...`, `You've hit your Sonnet limit ...`. Session and weekly limits are shared across models. Source: https://code.claude.com/docs/en/errors.md ("You've hit your session limit").
- In `-p` JSON/stream-json the final `result` event has `is_error: true` and the `subtype` still `"success"`; the message is in `result`. So check `is_error`, not `subtype`. Source: https://code.claude.com/docs/en/headless.md.
- The assistant message carries `error: "rate_limit"` (SDKAssistantMessageError). A 529 is `server_error`/`overloaded` and is not a quota problem. Source: typescript.md `SDKAssistantMessageError`.
- A `rate_limit_event` with `status: "rejected"` is expected, with `resetsAt` and `utilization`. Documented fields are optional, so `resetsAt` presence is likely but not guaranteed. Exit code is not documented (unverified; assume non-zero but do not rely on it, rely on `is_error`).
- `errorCode: "credits_required"` means the included usage is exhausted and the session cannot continue without buying credits.
- Optional env `CLAUDE_CODE_RETRY_WATCHDOG` (+ `CLAUDE_CODE_RETRY_WATCHDOG_MAX_USAGE_LIMIT_WAIT_MS`) makes the CLI wait for the reset itself. Avoid it: the pipeline wants its own control.
- Warning near the limit (`You've used 85% of your session limit`) is shown by the CLI; in stream-json it corresponds to `allowed_warning`.

## `--model` and `--effort` in `-p`

- `--model claude-sonnet-5-5` works: verified, the `system/init` event reports `model: "claude-sonnet-5-5"`, `/usage` ran (no model call though, so acceptance by the API is not proven; aliases `sonnet` -> Sonnet 5.5, `opus` -> Opus 5.5, `haiku` -> Haiku 5.5 per https://code.claude.com/docs/en/model-config.md). Full ids such as `claude-opus-5-5` are documented examples.
- `--effort`: values `low|medium|high|xhigh|max` (and `ultracode`); Sonnet 5.5, Opus 5.5, Haiku 5.5 support all of them; default is `medium`. Source: https://code.claude.com/docs/en/cli-reference.md and model-config.md. An unsupported level for a model degrades to the highest supported level at or below it.
- An invalid value does NOT fail: `--effort bogus` printed `Warning: Unknown --effort value 'bogus' — ignoring it and using the default effort. Valid values: low, medium, high, xhigh, max.` and continued (observed). So "the harness will complain" means only a warning on stderr; a typo silently falls back to the default. Consider checking stderr or validating against the 5 values if that matters.
- `CLAUDE_CODE_EFFORT_LEVEL` env var overrides `--effort`; make sure it is unset in the child environment.

## Auth expiry (important for unattended runs)

Observed on every run: `Warning: this sign-in can end at any time from now until 2026-12-19. ... Run claude auth login now, or use claude setup-token for unattended jobs.` and `claude auth status` shows `loginExpiresAt: 2026-12-19T23:13:43Z`. The pipeline should treat an authentication failure (`error: authentication_failed`) as fatal, and the user may need `claude auth login` or `claude setup-token` (long-lived token for unattended jobs; note `--bare` ignores OAuth entirely, so do not use `--bare`). Source: command output; https://code.claude.com/docs/en/cli-reference.md (`auth status`, `loginExpiresAt`).

## Recommendation for the pre-call limit gate

1. Gate: before each model call (or at most once per N seconds, cache 1-2 min, since `/usage` hits a server endpoint that can itself be rate-limited) run
   `claude -p "/usage" --output-format stream-json --verbose --tools "" --setting-sources "" --strict-mcp-config --no-session-persistence < /dev/null`
   and parse the `assistant` event's `usage_report.rate_limits.limits`: take the rows with `kind == "session"` (5h) and `kind` starting with `weekly` (max `percent`). Compare `percent/100` against the threshold; if above, sleep until `resets_at` (+ small margin, e.g. 30-60 s) of the exceeded window, then re-check (do not trust a single sleep).
2. Fallbacks: if `usage_report`/`rate_limits` is missing or null, fall back to regex on `result` text ("Current session: N% used ... resets ..."), and if that fails too, treat as unknown: log it and either proceed with the safety net (3) or retry the gate a few times, rather than silently passing.
3. Safety net after every real call: parse `rate_limit_event` (`status`, `utilization`, `resetsAt`) and the final `result.is_error`. If `is_error` is true or `status == "rejected"` or `assistant.error == "rate_limit"`, do not count the chapter as failed, and wait until `resetsAt` (or the `resets ...` time in the message, or the `/usage` reset) and retry. Update the cached usage from the event's `utilization` when present.
4. Because `usage_report` is experimental and `rate_limit_event.unifiedWindows` is undocumented, keep parsing in one small adapter with tolerant field access and a test that runs against a recorded sample (the sample from this research is the JSON shape above).
5. Weekly window: reset is up to days away. Decide up front whether the gate should wait (multi-day sleep) or stop the run and report.
