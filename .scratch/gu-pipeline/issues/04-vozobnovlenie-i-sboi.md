# 04: Resume and failure handling

**What to build:** a run that can be killed at any moment and restarted safely.
- Progress is derived from the committed translation files only.
- Drafts of an uncommitted пачка are discarded and the пачка is redone from scratch in a fresh session.
- Network and 5xx failures are retried without a cap, with a `HH:MM total_wait_time` line every 5 minutes.
- A hard failure writes a record to `flags.jsonl` and stdout with the check and `session_id`.

See spec: Progress, Ledger, user stories 12, 39, 40.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Killing the process mid-пачка and restarting redoes that пачка. Committed пачки are untouched.
- [ ] No separate state file exists: git and files are the state.
- [ ] Network and 5xx errors from the Движок lead to a retry with backoff and a progress line every 5 minutes.
- [ ] Each hard failure appends to `flags.jsonl` (глава, check, `[n]` when known, excerpt, `session_id`) and the run stops.
