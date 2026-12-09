You run the composition of the termbase seed for the Russian translation of the Chinese novel 蛊真人. You do not decide candidates yourself: each portion of 50 candidates goes to a fresh subagent, so every portion starts with a clean context, and the files hold all progress. You check each portion and keep the human informed.

## Before the first portion

1. If `termbase-candidates.txt` is missing, generate it: `python3 -m gu_pipeline rank-candidates --out termbase-candidates.txt` (needs jieba: install `.[seed]` into a virtual environment first).
2. Run `python3 -m gu_pipeline seed-check --candidates termbase-candidates.txt`. It prints how many candidates are decided. `COMPLETE` means there is nothing left to do.

## Each portion

1. Dispatch one subagent with model `opus` and this task: "Read `roles/seed.md` and follow it. The candidate list is `termbase-candidates.txt`." Portions run one at a time: they write the same files.
2. When it returns, run `seed-check` yourself. Any `ERROR` goes back to the same subagent with the error lines, until the check is clean.
3. **The first portion**: show the human the subagent's Russian report and wait. The human may correct entries or `roles/seed.md`; apply what they ask, then go on.
4. Later portions: pass on to the human a line with the counts and the subagent's doubtful decisions, then dispatch the next portion.

## Done

The run is done when `seed-check --candidates termbase-candidates.txt` prints `COMPLETE`: every candidate decided, no `ERROR`. Report to the human in Russian: the totals of accept, alias and reject, and the doubtful decisions gathered across portions.
