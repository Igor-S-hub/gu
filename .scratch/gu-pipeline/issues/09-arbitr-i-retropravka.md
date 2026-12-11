# 09: Арбитр and ретроправка

**What to build:** at the first пачка boundary where the global глава number reaches the next multiple of the period (default 50), the script runs the арбитр over the queue.
- **Input.** The арбитр receives excerpts the script pulls from the оригинал and translation for each item. It returns decisions plus a Russian log.
- **Applying a variant change:**
  - the old variant becomes `устаревший`;
  - affected глав are found by zh in the оригинал;
  - the ретроправка call fixes only the sentences with the term;
  - the term check confirms the old variant is gone.
- **Commit.** Applied results are committed.
- **Report.** Every run writes `arbiter/NNNN.md`, even with an empty queue. A missed run is caught up first on resume.

See spec: Periodic steps, user stories 29–33.

**Blocked by:** 04, 06, 07

**Status:** resolved

- [x] The period is set in the config. The boundary rule works with пачки that skip over the exact multiple.
- [x] The арбитр and the ретроправка only return results; the script edits the термбаза and the глав.
- [x] Leftover old-variant hits after the ретроправка become флаги.
- [x] The default is to keep the fixed variant: decisions without a change leave the термбаза untouched.
- [x] Each call is logged in `usage.jsonl` as its own step.

## Answer

Implemented in `gu_pipeline/arbiter.py` (boundary rule, strict арбитр answer format, ретроправка, one commit; the answer formats are in gu-prompts/06), `termbase.py` (`supersede`, `rewrite_text`), `prompt.py` (`arbiter`, `retropravka`), `runner.py` (`_periodic`: catch-up of missed runs at the start, then after every accepted пачка), `common.py` (shared `HardStop`, paths) and `config.py` (`arbiter_period`, default 50; the арбитр is on when `[steps.arbiter]` is set and then needs `[steps.retropravka]`; the confirming term check follows `term_check`). `pipeline.toml` got the `pravka`, `arbiter` and `retropravka` steps. A boundary is a multiple of the period; the run happens at the first пачка whose last глава number reaches it and writes `arbiter/NNNN.md` (NNNN = the multiple), even with an empty queue (no call). An unparseable арбитр answer is retried once, then the run stops with the queue intact. Role files `roles/arbiter.md` and `roles/retropravka.md` are inputs and are not written here. Tests: `tests/test_arbiter.py`.

Also fixed the ticket 08 leftovers: the runner docstring, the `CardError` text in the летописец stop reason, and soft флаги kept when the летописец stops the run.

Review fixes: the leftover check after the ретроправка always runs (independent of `term_check`); the script enforces "only sentences with the term" (a corrected paragraph may only drop sentences that contain the old variant, otherwise that paragraph's change is rejected and flagged `retropravka`); excerpts and ретроправка both find the term by zh plus aliases.

Boundary 400 fixes: only paragraphs whose translation still holds the old variant (any word form) go to the ретроправка, so a common zh no longer costs a call per глава; an interrupted boundary resumes from `arbiter/<boundary>.progress.json` (the арбитр answer and each глава's result, tied to the queue and термбаза, removed on commit) instead of repeating every call.
