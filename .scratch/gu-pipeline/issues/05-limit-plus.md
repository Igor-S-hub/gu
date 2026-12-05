# 05: Codex Plus usage limit

**What to build:**
- Before each пачка, the script reads both limit windows (5 hours, week) through `codex app-server` (`account/rateLimits/read`).
- If either window is at or above the configured threshold (default 80%), it waits until `resetsAt` + 2 min and checks both windows again.
- A "usage limit" error from the Движок discards the пачка, waits until the reset and redoes the пачка.
- The script never spends a limit-reset credit.

See spec: user stories 36–38, 42.

**Blocked by:** 01, 02

**Status:** ready-for-agent

- [ ] The limit read is part of the Движок module (the only Codex-facing module).
- [ ] The threshold is set in the config.
- [ ] While waiting, stdout shows the window and the reset time.
- [ ] A "usage limit" error mid-пачка leaves nothing committed, and the пачка is retried after the reset.
- [ ] `usage.jsonl` records carry `usedPercent` of both windows.
- [ ] Verified once against the real `app-server` (read only).
