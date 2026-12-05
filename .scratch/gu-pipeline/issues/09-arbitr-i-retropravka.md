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

**Status:** ready-for-agent

- [ ] The period is set in the config. The boundary rule works with пачки that skip over the exact multiple.
- [ ] The арбитр and the ретроправка only return results; the script edits the термбаза and the глав.
- [ ] Leftover old-variant hits after the ретроправка become флаги.
- [ ] The default is to keep the fixed variant: decisions without a change leave the термбаза untouched.
- [ ] Each call is logged in `usage.jsonl` as its own step.
