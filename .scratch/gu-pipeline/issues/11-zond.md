# 11: Зонд

**What to build:** `probe <volume>/<n>` translates a single глава with an empty карточка against the current термбаза. It runs the same steps as `run` up to and including the soft checks and the правка, writes the result to a separate output location, and merges, queues and commits nothing to the main state.

See spec: Commands, user stories 45, 46.

**Blocked by:** 06, 08

**Status:** in-progress (code done, real runs on 4/18 and 5/298 pending)

- [x] After a probe, the термбаза, the карточка, the arbiter queue and the git history are unchanged.
- [x] The probe's calls are logged in `usage.jsonl` and marked as a probe.
- [ ] Runs on 4/18 and 5/298. (Fake-Engine only; no real codex run, no real role/style files yet.)

## Answer

`python -m gu_pipeline probe <volume>/<n> [--config] [--original] [--root] [--out]` calls `runner.probe`. It reuses the run-loop pieces: the limit gate and retry in `_call_step`, `_validate` (split out of `_accept`: parse, hard checks, soft checks, правка), `_soft_pass` and the prompt builder. It uses an empty `Card()` and the current termbase, and tests it with a fake Engine. It runs no летописец, merge, queue, commit or arbiter step.

The result goes to `probe-output/volume N/n.md`, with флаги in `n.flags.jsonl`. `probe-output/` is in `.gitignore`. Every call is logged in `usage.jsonl` with `"probe": true`. A hard failure raises HardStop and writes nothing. Tests: `tests/test_probe.py`.

Not done: runs on 4/18 and 5/298 need real codex and the role/style files.
