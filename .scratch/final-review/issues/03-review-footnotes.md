# Review the footnotes from the start of the project

Type: task
Status: resolved

## Question

Which deleted or rewritten footnotes should come back, and which of the remaining ones should go? Criterion: see [Agree the review method](01-agree-review-method.md).

Scope, counted by script: about 154 deleted and 67 rewritten in the 46 `note_reviewer: boundary` commits, 311 footnotes now in `translation/ru`. Recover deleted ones from those commits' diffs; verdict logs are in `notes-review/`. Some deletions were already restored by hand: check the current text first. About 4 reviewers.

Leads:
- The user saw a footnote worth removing in a volume 2 chapter.
- Backlog ticket `.scratch/backlog/issues/06-note-reviewer-removed-useful-footnote.md`: footnotes on name switches and author slips were deleted. For these, propose a fix of the text.
- The note_reviewer saw one paragraph only. In chapter 1340 it missed that the joke is paid off two lines later ([02-tail.md](../findings/02-tail.md), D2), so judge deletions of "worn idiom" footnotes with the scene around them.

## Answer

Reviewed 2027-01-02, chapters 1-2300: 512 events (154 deleted, 59 rewritten, 299 present; the "67 rewritten" above was a miscount, the logs also give 59). 130 findings; nothing is applied, the user decides in [Decide on the arbiter and footnote findings](06-decide-arbiter-footnotes.md).

- Findings by chapter range: [1-338](../findings/03-1.md), [340-806](../findings/03-2.md), [807-1518](../findings/03-3.md), [1541-2067](../findings/03-4.md), [2067-2299](../findings/03-5.md).
- The sections "return", "rewrite" and "correct the text" (64 findings) were checked by a second agent: [slices 1-2](../findings/03-check-a.md), [slices 3-5](../findings/03-check-b.md). 62 confirmed, 2 doubtful (4-16, 5-6), none refuted. Some are confirmed with additions, so read the check beside the finding. "Remove", termbase and taste findings had no second check.
- Main pattern: the note_reviewer deleted footnotes about author slips and left the slips in the text.
- The volume 2 footnote the user noticed is not identified. Likeliest: chapters 343, 252, 259, 329, 322.
