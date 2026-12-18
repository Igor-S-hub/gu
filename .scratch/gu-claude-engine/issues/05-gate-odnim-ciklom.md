# 05: Limit gate as one loop

**What to build:** waiting for limits is one predictable loop, before a call and after a usage-limit failure alike: read the limits of the next step's движок; if both windows are under `limit` / `limit_week`, go; otherwise, or if the limits are unknown, print a ledger line, nap 5 minutes against the wall clock, read again in waiting mode. The separate wait-until-reset-plus-margin logic is removed; a malformed limit payload is a hard stop. See spec: Gate (one loop).

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] The engine API reads limits for a given движок, in "before a call" or "waiting" mode; the runner passes the step's движок.
- [ ] Limits can be "unknown"; the gate treats that as not ok and naps.
- [ ] After a usage-limit failure the unit is discarded as today and the same loop runs.
- [ ] The window-length field of the limits type is dropped.
- [ ] Run-loop tests (injected limits, fake clock/sleep): under → go; over → nap and recheck; unknown → nap and recheck; after a usage-limit failure → same loop; the gate uses the step's движок; ledger line printed; malformed payload → hard stop.
