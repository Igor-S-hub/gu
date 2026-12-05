# 10: Рецензент примечаний

**What to build:** on the same period boundary as the арбитр, the script collects the footnotes added since the last run, each with its zh phrase and translation, and sends them to the рецензент примечаний.
- **Verdicts:** keep, delete, replace the note text, or replace a phrase.
- **Applying them:**
  - delete removes the mark and the definition;
  - replace swaps the whole note text;
  - a phrase replacement is applied only on an exact match, otherwise it becomes a флаг.
- **Then:** the script renumbers footnotes, re-runs the checks and commits.

See spec: user stories 34, 35.

**Blocked by:** 03, 09

**Status:** ready-for-agent

- [ ] The step can be switched off in config.
- [ ] Only footnotes added since the previous run are sent.
- [ ] Hard checks still pass after the verdicts are applied, otherwise the changes are discarded with a флаг.
- [ ] The call is logged in `usage.jsonl`.
