# Review the arbiter's verdicts

Type: task
Status: open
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
