# 07: Claude limits

**What to build:** the gate works for Claude steps without spending model calls and without hammering the usage endpoint. The Claude module caches the last known limits with the wall-clock time they were obtained. Before a call it uses the `rate_limit_event` of the previous call (`unifiedWindows.five_hour` / `.seven_day`: `utilization` 0..1, `resetsAt`); with no such event (start of run, or the last call had none) it asks `/usage`. While waiting it uses the cache and asks `/usage` only when the cached value is at least 30 wall-clock minutes old. `/usage` (`claude -p "/usage"`, same isolation flags, `stream-json`) is read from the top-level `usage_report.rate_limits.limits[]` of the `assistant` event (`kind` `session` / `weekly_all`, `percent`, `resets_at`); `limits: null` means unknown; any other unexpected shape is an error; the human-readable text is never parsed. See spec: Claude limits; research in `research-usage-null.md`.

**Blocked by:** 05, 06

**Status:** ready-for-agent

- [ ] The previous call's `rate_limit_event` is used before the next call, with no `/usage` request.
- [ ] `/usage` is asked at the start of a run and when the last call had no event.
- [ ] While waiting, `/usage` is not asked again within 30 wall-clock minutes, and is asked after; timing uses wall-clock time, so a host sleep does not skew it.
- [ ] `limits: null` → unknown (the gate naps); unexpected shape → error.
- [ ] Tests (faked `subprocess`, fake wall clock) cover all of the above with fixtures recorded from real `/usage` and stream-json output.
- [ ] A Claude step runs end-to-end through the gate in a run-loop test with a fake Claude CLI.
