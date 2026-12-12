# 05: Codex Plus usage limit

**What to build:**
- Before each пачка, the script reads both limit windows (5 hours, week) through `codex app-server` (`account/rateLimits/read`).
- If either window is at or above the configured threshold (default 80%), it waits until `resetsAt` + 2 min and checks both windows again.
- A "usage limit" error from the Движок discards the пачка, waits until the reset and redoes the пачка.
- The script never spends a limit-reset credit.

See spec: user stories 36–38, 42.

**Blocked by:** 01, 02

**Status:** resolved

- [x] The limit read is part of the Движок module (the only Codex-facing module).
- [x] The threshold is set in the config.
- [x] While waiting, stdout shows the window and the reset time.
- [x] A "usage limit" error mid-пачка leaves nothing committed, and the пачка is retried after the reset.
- [x] `usage.jsonl` records carry `usedPercent` of both windows.
- [x] Verified once against the real `app-server` (read only).

## Answer

- `engine.read_limits()` spawns `codex app-server` and sends only `initialize`, `initialized`, `account/rateLimits/read` (protocol verified once, read-only, against the real server; reset credits in the response are ignored). `parse_rate_limits` is fixture-tested.
- `limit_threshold` (default 80) is in `pipeline.toml` / `Config`.
- `runner._gate` runs before each пачка: if either window is at/above the threshold it prints `ЛИМИТ: окно ..., сброс ..., ждём до ...`, sleeps until `resetsAt` + 2 min and re-reads both windows. `sleep`, `clock`, `limits` are injectable.
- A `usage_limit` failure no longer stops the run: the answer is discarded (nothing written), the run waits for the exhausted window reset + 2 min and redoes the пачка.
- `usage.jsonl` records carry `usedPercent` with `5h` and `week`.
- Verified 2026-12-05: one read-only `account/rateLimits/read` call against the real `codex app-server` returned `result.rateLimits.primary/secondary` with `usedPercent`, `windowDurationMins` (300 / 10080), `resetsAt` (epoch seconds); shape is recorded in a comment in `engine.py`.
- `usedPercent` in `usage.jsonl` comes from the gate reading taken before the call, not after it.
- A stale `resetsAt` still waits at least the 2 min margin; after a usage-limit error with no window over the threshold, the window with the highest `usedPercent` is waited on.

Final review fix: a usage-limit error anywhere in a пачка (translator, правка, летописец, shrink) or in a periodic step discards the whole unit; after the wait it is redone from the translator in fresh sessions (`LimitRestart`). Network/5xx retry stays per call.

Replay after a restart: the whole unit is still discarded and restarted on a usage limit, but its finished steps are no longer redone: `_call_step` replays them from their finished sessions (see ticket 04). A replayed call makes no engine call, so the limit gate does not run for it and it has no `usedPercent`; it is not written to `usage.jsonl` either. The replay bookkeeping is reset on `LimitRestart`, so the same sessions can be replayed again in the new attempt.
