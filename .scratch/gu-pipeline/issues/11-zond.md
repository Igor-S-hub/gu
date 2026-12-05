# 11: Зонд

**What to build:** `probe <volume>/<n>` translates a single глава with an empty карточка against the current термбаза. It runs the same steps as `run` up to and including the soft checks and the правка, writes the result to a separate output location, and merges, queues and commits nothing to the main state.

See spec: Commands, user stories 45, 46.

**Blocked by:** 06, 08

**Status:** ready-for-agent

- [ ] After a probe, the термбаза, the карточка, the arbiter queue and the git history are unchanged.
- [ ] The probe's calls are logged in `usage.jsonl` and marked as a probe.
- [ ] Runs on 4/18 and 5/298.
