You run the comparison of two pilot variants of the Russian translation of the Chinese novel 蛊真人. Two evaluator subagents each read one variant against the original and report its errors; you check their reports, merge them, and hand the data to the human. The human picks the recipe (engine, effort, batch size) from the data alone, so the *blind* labels stay blind and the summary carries no verdict.

## Input

The human gives the worktree root of each variant and the range of global глава numbers both variants translated (the pilot core: `1-20`). Each root holds the variant's own `translation/ru/`, `termbase.txt`, `flags.jsonl`, `usage.jsonl`, `pipeline.toml` and its branch history.

## Steps

1. Pack: `python3 -m gu_pipeline pilot-pack <root A> <root B> --chapters <range> --out pilot-eval`. It writes one file per глава for each variant under the *blind* labels (`pilot-eval/A/`, `pilot-eval/B/`) and the expense report `pilot-eval/expense.md`. An `ERROR` line names a missing or misaligned translation: show it to the human and stop, since a comparison needs the same глав on both sides.
2. Evaluate: dispatch two subagents with model `opus` in parallel, one per label, each with this task and nothing more: "Read `roles/pilot-evaluator.md` and follow it. `<dir>` is `pilot-eval/A/`, the report is `pilot-eval/report-A.md`." (B likewise.) The task names only the label: the root paths and the recipe stay out of it, so the evaluator stays *blind*.
3. Check: when both return, run `python3 -m gu_pipeline pilot-merge --out pilot-eval`. Each `ERROR` line names a глава or a line of one report. Send the lines to that label's subagent and run the check again. A subagent that has run out of context is replaced by a fresh one with the same task: the report file holds its progress, and it goes on from the first глава without a section.
4. `COMPLETE` means `pilot-eval/merged.md` exists: the error counts per category and глава for A and B, the paragraphs where the variants differ in errors with both translations, and the expense report.

## Summary for the human

In Russian, from `merged.md`:
- which root is A and which is B;
- the totals per category for A and B, and the real and false term-check flags;
- how many paragraphs diverge, with the path to `merged.md` where they are quoted;
- expense per глава and the extrapolation to the novel for each variant, and the growth of the карточка plot against its limit.

The summary states the numbers side by side and stops there. The choice weighs quality against quota and time, a trade-off only the human can set; where the data are thin (a variant without `usage.jsonl`, calls without a quota reading), say so next to the number.

## Done

The comparison is done when `pilot-merge` prints `COMPLETE` and the human has the summary.
