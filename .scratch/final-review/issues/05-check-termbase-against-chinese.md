# Check the termbase against the Chinese

Type: task
Status: resolved
Blocked by: 02

## Question

Which Russian variants misread their Chinese term, clash with another entry, or render a shared component differently without reason?

Scope: 3658 current entries whose zh first appears after 95bde71, and 1987 older ones: first seen after the seed 5e27a71 up to 9f9b590 (1896), and after 08d3655 up to d47180f (91). Other entries only when they conflict with these. Recompute the lists by script and compare the counts first; [Settle the tail](02-settle-tail.md) may have shifted them slightly.

About 10 reviewers, sliced by type so that similar names sit together. A reviewer looks up the term in `original/` when the entry alone does not settle it. Give each the relevant script findings: identical Russian for different zh (池家/驰家, 唐家/汤家, about 80 groups with new entries), base and suffixed forms that differ (122 pairs), components such as 海域, 部族, 太古. Place-name capitalization follows `style.md`.

## Answer

2027-01-02. The recount matched: 3658 + 1896 + 91 entries, all read by 17 opus reviewers (16 slices by type, one on entries compared with each other). Seven sonnet agents then tried to refute every serious and medium finding.

- **Findings**: 91 serious, 175 medium, some repeated between files. Verdicts: 213 right, 47 partly right, 6 wrong (04-4, 05-4, 01-12, 11a-4, 12b-8, 12b-9). The mechanical lines were only sampled; two are wrong (十尊仙胎蛊 in 05-13, 地鼠群 in 05-10b).
- **Files**: `findings/05-<slice>.md`; verdicts in `findings/05-check-<letter>.md`. Where they differ, the check holds: it has the corrected name and the number of chapters. Letters: a = 02, 03; b = 04, 05; c = 13, 01; d = 06, 07; e = 08a-08c; f = 10a, 10b, 11a; g = 11b, 12a, 12b.
- **Limit**: entries that raised no suspicion were judged from their line and one excerpt, not from the chapters.

Causes that recur:
1. The short form of a name was translated apart from the full one, so one gu has two or three names. The largest class among the serious ones.
2. An entry with no limiting note, or with a wrong one, damaged ordinary text: 独角 «козел Дуцзяо» (07-1), 龙息 (13-4), 浪迹天涯 (13-13), 三长老 (12b-1), «гу Перевоплощение» invented in chapter 938 (13-2). Renaming does not cure these: the places are edited by sense.
3. Author slips (01-1, 02-8, 05-5, 12a-5 and others): they join the list of decision 2 in [Decide on the arbiter and footnote findings](06-decide-arbiter-footnotes.md).

The choices for the user are in [Decide on the termbase findings from the Chinese check](07-decide-termbase-findings.md). Input data and the script: `data/termbase/`.
