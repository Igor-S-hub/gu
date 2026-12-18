# Why `claude -p "/usage"` sometimes has no structured usage data

Claude Code 2.1.352, subscription OAuth login. All runs: `claude -p "/usage" --output-format <fmt> [--verbose] --tools "" --setting-sources "" --strict-mcp-config --no-session-persistence </dev/null`. 15 runs, no model calls (cost 0).

## Key findings

1. `usage_report` is a TOP-LEVEL field of the `assistant` event (sibling of `message`, not inside `message`). It was never wholly null in any run. What is intermittently null is `usage_report.rate_limits.limits` (the whole `rate_limits.limits` array). Parsers that look at `message.usage_report` always see "missing".
2. When `limits` is null, the `result` text still contains the "Current session: N% used / Current week (all models)" lines. Those lines are the last-known data (client-side fallback), so the text is NOT proof that the live fetch worked.
3. The cause is a failed live request. Debug output (`--debug-file`) of every null run shows `fetchUtilization: GET /api/oauth/usage (attempt 1)` followed about 0.4-0.6 s later by `[ERROR] Failed to load usage data:` (empty message, no status code logged). The populated runs are the ones where that GET succeeded. No sign of a local cache file under `~/.claude` (nothing modified by runs except projects/debug/telemetry).
4. Most likely reason for the failure is server-side rate limiting (HTTP 429) of `/api/oauth/usage`. This is an inference: the status code is not logged by the CLI. The inference rests on the public reports below, not on a direct observation.
5. Env, cwd and output format are not the cause. Populated and null runs occurred with inherited env, `env -u CLAUDE_*`, `env -i HOME PATH`, cwd /tmp and the repo dir. `--output-format json` has no `usage_report` at all (only the `result` text), so use `stream-json`.
6. The failure is bursty and endpoint-state dependent, not tied to idle time. Runs r1-r2 failed, r3-r6 succeeded, r8 failed, r9-r10 succeeded, r11-r15 failed (r12-r15 over about 4.5 min, including one 3.7 min after the previous run). A 5-minute gap did not guarantee success: the endpoint was still failing at the end of the session.

## Run table (times UTC, 2026-12-18)

| run | time | env | cwd | format | limits | exit | duration |
|---|---|---|---|---|---|---|---|
| r1 | 14:50:28 | inherited | /tmp | stream-json | NULL | 0 | 2.0 s |
| r2 | 14:51:33 (60 s later) | inherited | /tmp | stream-json | NULL | 0 | 1.6 s |
| r3 | 14:51:35 | inherited | /tmp | stream-json | populated | 0 | 1.8 s |
| r4 | 14:51:36 | unset CLAUDE_* | /tmp | stream-json | populated | 0 | 1.2 s |
| r5 | 14:51:41 | env -i HOME PATH | /tmp | stream-json | populated | 0 | 1.5 s |
| r6 | 14:51:42 | inherited | repo dir | stream-json | populated | 0 | 1.5 s |
| r7 | 14:51:44 | inherited | /tmp | json | no usage_report field in format | 0 | 1.6 s |
| r8 | 14:53:13 (after 75 s idle) | inherited, debug | /tmp | stream-json | NULL | 0 | 1.8 s |
| r9 | 14:53:15 | inherited | /tmp | stream-json | populated | 0 | 1.7 s |
| r10 | 14:53:36 | inherited | /tmp | stream-json | populated | 0 | 1.4 s |
| r11 | 14:54:23 | inherited | /tmp | stream-json | NULL | 0 | 1.7 s |
| r12 | 14:54:44 | inherited, debug | /tmp | stream-json | NULL | 0 | 1.7 s |
| r13 | 14:54:51 | inherited, debug | /tmp | stream-json | NULL | 0 | 2.0 s |
| r14 | 14:58:39 | inherited, debug | /tmp | stream-json | NULL | 0 | 2.1 s |
| r15 | 14:58:44 | env -i HOME PATH | /tmp | stream-json | NULL | 0 | 2.0 s |

The populated rows had `rate_limits.limits[]` with `kind`, `group`, `percent`, `resets_at` (ISO, +00:00), `scope`. Null rows still exit 0 and contain the text.

## Docs and sources

- Agent SDK TypeScript reference (https://code.claude.com/docs/en/agent-sdk/typescript): `usage_report` (SDKUsageReport) on the assistant message for `/usage`, needs Agent SDK >= 0.3.273; `rate_limits` can be null when Claude Code cannot fetch plan usage, e.g. the OAuth token lacks the `user:profile` scope (setup-token tokens do not qualify). Reported via search summary; the exact wording was not re-read from the page.
- https://github.com/anthropics/claude-code/issues/31637 : `/api/oauth/usage` rate-limits aggressively (about 5 requests per token before 429, no Retry-After, block can last hours).
- https://github.com/anthropics/claude-code/issues/32503 and #47495 : `/usage` fails with a rate-limit error.
- Reports that polling (e.g. every 10 s) keeps the account blocked; the TUI shows "last-known usage" (cached up to 60 min) when the request fails.

## Conclusions

- What makes it null: the live GET `/api/oauth/usage` fails (probably 429). It is not caused by env, cwd, format or cache coldness. The 2 populated + 2 null observations in the task fit an endpoint that succeeds sometimes and fails sometimes.
- Reliability under a 5-minute poll: not guaranteed. I could not show that 5-minute spacing avoids it (still failing 3.7 min after the previous run, though my own burst of about 15 calls in 8 minutes may have caused the block). Each run is itself a request to the rate-limited endpoint, so a poll adds to the problem if blocked. Unverified: whether a quiet period of several minutes reliably clears it.
- Recommended handling: treat `limits == null` as "unknown" (error / retry next tick), never as 0%, and never fall back to the `result` text, which may be stale last-known data. Per the stated policy this is strict: the parser fails when `limits` is null.
- Recommended command (env does not matter; no need to scrub `CLAUDE_*`):

```
claude -p "/usage" --output-format stream-json --verbose --tools "" --setting-sources "" --strict-mcp-config --no-session-persistence </dev/null
```
  Parse the `assistant` event's top-level `usage_report.rate_limits.limits[]` (rows with `kind` `session` / `weekly_all`, `percent`, `resets_at`). Use `stream-json`; `json` has no structured report. Optional for diagnosis: `--debug-file <path>` and grep for `Failed to load usage data`.
- Caveat: the fixed 5-minute sleep-and-recheck loop requested by the user matches this: a null tick just means "sleep 5 min and ask again", which is also the least aggressive polling pattern.
