# Review the arbiter's verdicts

Type: task
Status: resolved
Blocked by: 02

## Question

Where was the arbiter right, where wrong, and what did it leave unfixed in reports 0900-2300? The tail is already settled in [Settle the tail, chapters 2301-2334](02-settle-tail.md). Depth per verdict type: see [Agree the review method](01-agree-review-method.md). About 6 reviewers; split by verdict type, then by volume.

Data:
- `../data/arbiter-verdicts.json`: 767 rows `[boundary, item, global chapter, kind, verdict, text]`.
- `../data/arbiter-locals.json`: the 140 locals with volume, file, paragraph, instruction and current Russian paragraph. Some instructions name extra paragraphs.
- What the arbiter saw: `git show <arbiter commit>^:arbiter-queue.txt`.

Known leads, unverified by a reviewer:
- 1850 №6 turned the generic 三长老 into «третий старейшина клана Ци», also in chapters 407, 704, 854 and 1222, whose originals have no 戚.
- Rejected: 856 曝光蛊, 1156 游子仙蛊, 1396 斗蛊, 1942 碎梦, 2145 气相.
- Old variants left: heading of v5/857, v5/132, v5/135, v6/102, v6/130, v6/318, v3/132, v4/158, heading of v2/31.
- Short and full names of one gu differ: 态度/态度蛊, 变形/变形仙蛊, 剑遁/剑遁仙蛊, 时运/时运仙蛊.
- 不甘之心 went from the user-approved «непримиримое сердце» back to «сердце неуспокоенности».
- The locals for 1445 and 1471 (魂啸) are settled in [Settle the tail](02-settle-tail.md); skip them.

## Answer

Reviewed 2027-01-02. In full: 22 changes, 5 rejected, 138 locals (the two 魂啸 ones were settled with the tail), 159 kept objections, all 20 alias keeps. By sample: 66 common_word and 17 collision verdicts. 142 findings, duplicates included; nothing is applied, the user decides in [Decide on the arbiter and footnote findings](06-decide-arbiter-footnotes.md).

| Slice | Findings | Second check |
|---|---|---|
| changes, rejected, leads | [04-1](../findings/04-1.md), 15 | [check-a](../findings/04-check-a.md) |
| locals 937-1609 | [04-2](../findings/04-2.md), 34 | [check-b](../findings/04-check-b.md) |
| locals 1611-2283 | [04-3](../findings/04-3.md), 45 | [check-c](../findings/04-check-c.md) |
| kept objections 863-1461 | [04-4](../findings/04-4.md), 17 | [check-a](../findings/04-check-a.md) |
| kept objections 1461-2262 | [04-5](../findings/04-5.md), 25 | [check-c](../findings/04-check-c.md) |
| sample of the rest; 16 remaining aliases | [04-6](../findings/04-6.md), 4; check-d part 2, 2 | [check-d](../findings/04-check-d.md) (the aliases had one reviewer only) |

Where a check file differs from a findings file, follow the check file: it corrects replacement texts, adds missed places and settles contradictions.

- **Right or wrong**: the sample gave 2 errors in 87, so the other 338 common_word and collision verdicts are not reviewed. Locals were nearly all right in substance but named too few paragraphs: take the places from the findings, never from the arbiter's instruction.
- **Main pattern**: one gu under two Russian names, because the short and the full zh are separate entries and the script refuses a ru that is already taken. These entries have to be merged by hand.
- **Second pattern**: a common word rendered as a name because the termbase note does not warn about the plain sense (石破天惊 in 13 chapters, 独角 in 8).
- **Leads**: 1850 №6 confirmed. Headings and leftovers: confirmed, except v5/132; in v2/31 the text is wrong, not the heading. 不甘之心 was not the arbiter's doing: `01eb25e` removed the entry in a deliberate cleanup of about 223 entries and the translator coined a new name. Compared by script: only 不甘之心, 泪冰 and 宋亦诗 came back under another name; of the removed terms still used after chapter 850, 诗情海 was checked and is inconsistent.
- **Not checked**: see the last point of each check file. The chapters of the large patterns (below) were only sampled.
