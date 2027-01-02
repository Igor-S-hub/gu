# Final review of the translation

Label: wayfinder:map

## Destination

The Russian text of all 2334 chapters, proofread and corrected on branch `final-review`: nothing known is left unfixed except what the user declined.

## Notes

- This map carries execution: tickets review, decide and edit, not only plan.
- The user decides, the session orchestrates. Reviewers only find, justify and propose; an edit is made only after the user approves the decision. The user approves decisions (a term, a class of edit), not single paragraphs.
- Session agents: reviewers run on opus, effort medium; editors and fact-finding on sonnet, effort medium. Run reviewers in waves of 5-6.
- Every agent stays under 100k tokens of context: slice its work to fit. The orchestrating session keeps its own context small and delegates side tasks.
- Be critical: check the user's claims against the repo and say when the evidence disagrees.
- Findings go to `.scratch/final-review/findings/<ticket>-<slice>.md`, in Russian, readable without knowing Chinese: current → proposed → why → confidence, serious ones first. Taste-only suggestions go to a separate list and are not applied.
- Fix threshold: errors of meaning, confused names or terms, names that clearly jar. "Could be slightly better" stays.
- The pipeline code is frozen: fix consequences in termbase and text, not the code. Do not run the pipeline.
- Rules for the text: `style.md`. Termbase format: `gu_pipeline/termbase.py`; it holds no ё.
- `translation/ru/volume N/M.md` mirrors `original/volume N/M.md`; termbase `first` and arbiter reports use the global chapter number.

## Decisions so far

- [Agree the review method](issues/01-agree-review-method.md): scope, order, approval flow and models for the arbiter, footnote and termbase reviews.
- [Research how to proofread a machine translation of a novel](issues/13-research-proofreading.md): compare with the original, keep finding apart from fixing, expect about half the errors per round, measure recall in the pilot.
- [Settle the tail, chapters 2301-2334](issues/02-settle-tail.md): queue, footnotes and dropped remarks decided and applied; renames in earlier chapters wait for the text edit.
- [Review the footnotes from the start of the project](issues/03-review-footnotes.md): 130 findings on 512 footnote events, risky ones double-checked; four general decisions are recorded in the arbiter-and-footnote decision ticket, the rest wait there.
- [Review the arbiter's verdicts](issues/04-review-arbiter-verdicts.md): 142 findings, double-checked; common-word and collision verdicts sampled at 2% errors and not widened; choices for the user are listed in the arbiter-and-footnote decision ticket.
- [Collect the user's remarks on volumes 1-2](issues/12-collect-reader-remarks.md): «терем» becomes «павильон», five footnotes of volume 2 go, repeated names are a class for the proofread; the author's repeats wait for the proofread method ticket.
- [Check the termbase against the Chinese](issues/05-check-termbase-against-chinese.md): 5645 entries read, 266 findings double-checked, 6 refuted; main cause is short forms translated apart from full ones; choices for the user are listed in the termbase decision ticket.

## Not yet specified

- Carrying out the full proofread: the slices and their order. Depends on [Pilot the full proofread](issues/15-pilot-full-proofread.md).
- Final consistency pass after the proofread: leftovers of old variants, footnote marks, headings, `: — ` after the author's words (backlog ticket 09).
- Building the six epubs and merging `final-review`.

## Out of scope

- Fixing the pipeline (backlog tickets 02, 04, 06): all chapters are translated. Only the consequences in the text are fixed here.
