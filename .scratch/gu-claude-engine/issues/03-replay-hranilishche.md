# 03: Replay on the pipeline's own store

**What to build:** replay of finished steps of an uncommitted unit (killed run, restart after a usage limit) works without Codex rollout files. After every successful real call the engine writes `input_hash` (sha256 of the role text with trailing whitespace stripped + NUL + stdin) into the `usage.jsonl` record and saves the answer text to a gitignored local directory keyed by session id. Replay matches step, `input_hash`, model, effort and unit keys and reads the stored answer; all other replay rules are unchanged. See spec: Replay store.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] The answer store is written only for successful real calls, never for replayed ones or failures.
- [ ] The answer directory is gitignored.
- [ ] Rollout reading is deleted from the Codex module.
- [ ] Records without `input_hash` (existing history) are never replayed.
- [ ] Existing replay tests pass against the store: same session replayed once, unfit sessions not replayed, role-file trailing whitespace still matches, a failed first answer is not replayed by its retry, code-only commit does not stop replay, a unit restarted after a usage limit replays its finished steps.
- [ ] The shared part's tests cover the hash ignoring trailing whitespace of the role text.
