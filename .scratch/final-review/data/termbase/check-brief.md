# Brief: double-check termbase findings

Other reviewers compared the termbase of a zh→ru novel translation (蛊真人) with the Chinese and proposed changes. You try to refute them. Read `style.md` at the repo root first, and `.scratch/final-review/issues/06-decide-arbiter-footnotes.md` from `## Comments` (already decided or already queued).

Check every finding in `## Серьезные` and `## Средние` of the files you are given. For each, from the sources and not from the reviewer's quote:
1. Is the claim true? grep the term in `original/volume */*.md` (always `| head -5` or `-l | wc -l`, lines are long: use `grep -o '.\{0,60\}TERM.\{0,80\}'`), read enough around it, and look at the same chapter in `translation/ru/`. Are the two things claimed to be one really one, or the reverse?
2. Does the proposed Russian obey `style.md`, read naturally, say what the Chinese says, and stay free in `termbase.txt`? If not, give a better one.
3. How many chapters of `translation/ru` really hold the form to be replaced? Count inflected forms by stem.
4. Is the entry to be changed in scope, i.e. not one the user has reviewed earlier (`+`/`-` in the reports of `data/termbase/`)? Say so when an older entry changes.

Skim `## Механические` and name only lines that are wrong.

Read-only except for your report. No network, no subagents, no git changes. Helper scripts only in `/tmp/05-check-<letter>/`. Stay under 100k tokens of context.

Report: `.scratch/final-review/findings/05-check-<letter>.md`, in Russian, readable without Chinese. One line per finding: `number | верно / верно частично / неверно | replaced in N chapters | final proposal | remark`, with a short paragraph only where you disagree or add facts. Write it as you go.

Reply: counts per verdict, then each finding you dispute or correct, one line each. Nothing else.
