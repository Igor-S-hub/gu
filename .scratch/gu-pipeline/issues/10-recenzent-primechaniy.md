# 10: Рецензент примечаний

**What to build:** on the same period boundary as the арбитр, the script collects the footnotes added since the last run, each with its zh phrase and translation, and sends them to the рецензент примечаний.
- **Verdicts:** keep, delete, or replace the note text; a delete or a replacement may come with a phrase replacement.
- **Applying them:**
  - delete removes the mark and the definition;
  - replace swaps the whole note text;
  - a phrase replacement is applied only on an exact match, otherwise the whole verdict becomes a флаг.
- **Then:** the script renumbers footnotes, re-runs the checks and commits.

See spec: user stories 34, 35.

**Blocked by:** 03, 09

**Status:** resolved

- [x] The step can be switched off in config.
- [x] Only footnotes added since the previous run are sent.
- [x] Hard checks still pass after the verdicts are applied, otherwise the changes are discarded with a флаг.
- [x] The call is logged in `usage.jsonl`.

## Answer

Implemented in `gu_pipeline/notes.py` (prompt: `prompt.note_reviewer`, hook: `runner._periodic`, config: `[steps.note_reviewer]` plus `note_review = false` to switch off).

- Runs on the арбитр boundary, after it. State is a file: `notes-review/NNNN.md` carries `Просмотрено до главы: N`; the next run sends only footnotes of глав above the latest earlier N. A missed boundary is caught up on resume.
- Verdicts (strict `<verdicts>`/`<log>`): `keep`, `delete`, `note | text`, plus `phrase | old | new` only beside a `delete` or `note` of the same id (gu-translation/08; fixed in gu-prompts/07, it had been a standalone verdict). A phrase applies only when `old` occurs exactly once in the paragraph with the mark, else the whole verdict of that id is skipped with a флаг `note_review`. After a phrase the term check runs (if `term_check`); new term findings become флаги.
- Footnotes are renumbered via `mechanics.render_md`, hard checks run per touched глава; a глава that fails keeps its old text and gets a флаг. One commit with the report.
- Step `note_reviewer` is logged in `usage.jsonl`. Tests: `tests/test_notes.py`.
