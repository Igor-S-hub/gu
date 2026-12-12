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

Replay exception to "a kill redoes that пачка from scratch": before a real engine call, `runner._call_step` checks whether an earlier finished Codex session answered exactly the same prompt and, if so, returns that answer instead of calling the Движок. Sources: `usage.jsonl` (successful, non-probe records newer than the last commit of translation data) and the rollout `~/.codex/sessions/.../rollout-*-<session_id>.jsonl` (`engine.read_rollout`: prompt and `task_complete.last_agent_message`). The stored prompt equals the stdin byte for byte, so the match is exact. Sessions named in `flags.jsonl` (they caused a hard stop) are never replayed; each session is replayed at most once per attempt (a retry of the same prompt reaches the Движок). A replayed answer is not written to `usage.jsonl` (no double counting) and prints `replayed from finished session_id ...`. Any failure falls back to the normal call. Tests: `tests/test_replay.py`.

Replay also requires the session to have run with the same `model`, `effort` and role file text as the current call (the rollout stores the role text in `session_meta.payload.base_instructions.text`, without trailing whitespace; verified on real rollouts of every step); a rollout without it is not replayed. A hard stop caused by an answer records that answer's `session_id` in `flags.jsonl` (including the termbase alias-merge stop in `_accept`), so the answer is not replayed again. Caution: after `git reset --hard` of a pipeline commit the sessions of the dropped unit become replay candidates again; to redo a unit with fresh sessions use `git revert` or delete the files and commit. There is no CLI switch.
