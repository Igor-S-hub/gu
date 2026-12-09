# 04: Resume and failure handling

**What to build:** a run that can be killed at any moment and restarted safely.
- Progress is derived from the committed translation files only.
- Drafts of an uncommitted пачка are discarded and the пачка is redone from scratch in a fresh session.
- Network and 5xx failures are retried without a cap, with a `HH:MM total_wait_time` line every 5 minutes.
- A hard failure writes a record to `flags.jsonl` and stdout with the check and `session_id`.

See spec: Progress, Ledger, user stories 12, 39, 40.

**Blocked by:** 02

**Status:** resolved

- [x] Killing the process mid-пачка and restarting redoes that пачка. Committed пачки are untouched.
- [x] No separate state file exists: git and files are the state.
- [x] Network and 5xx errors from the Движок lead to a retry with backoff and a progress line every 5 minutes.
- [x] Each hard failure appends to `flags.jsonl` (глава, check, `[n]` when known, excerpt, `session_id`) and the run stops.

## Answer

- Resume: progress is the first глава without a committed file; nothing is written before a пачка passes the hard checks, so a kill leaves only committed пачки, and the dirty-start check from 02 refuses stray files. No state file exists (tested).
- Retry: `runner._call_with_retry` retries `network` failures without a cap (backoff 5s doubling to 60s) and prints `HH:MM total_wait_time` every 5 minutes of accumulated waiting. `sleep` is injectable in `runner.run`; the Engine stays retry-free. Usage limit and other failures are not retried here (ticket 05 handles the limit).
- Hard failures: `ledger.record_flags` appends one record per defect to `flags.jsonl` (`chapter`, `check`, `n`, `excerpt`, `session_id`, `ts`) and the run stops; `failures.jsonl` is replaced by `flags.jsonl`.

Final review fixes: at startup, uncommitted drafts under `translation/ru` are discarded and listed (story 40); uncommitted `termbase.txt`, `arbiter-queue.txt` or карточка files may be hand edits, so the run refuses to start ("commit or revert your edits") and never discards them. Soft флаги are recorded in `flags.jsonl` and printed just before the commit, so they survive a crash in between.
