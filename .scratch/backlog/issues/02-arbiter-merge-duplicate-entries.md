# Arbiter cannot merge two termbase entries that name the same thing

Status: needs-triage
Type: task

## Problem

When the arbiter finds that two entries are one gu/place under different zh forms, its only tool is "change ru of entry A to the variant of entry B". That always fails in `_reject` with "вариант уже занят другой записью", because entry B holds the variant. The duplicate stays, and the text keeps two names for one thing.

Observed at boundary 0800:
- №5: `浪迹天涯仙蛊` «гу Скиталец» vs `浪迹天涯` «гу Странник» — the text used both names for one gu across ~30 places in volume 4.
- №17: `拔山仙蛊` «гу Корчеватель гор» vs `拔山` «гу Подъём горы».
- Same shape, not queued as an objection: `嫣红海` / `嫣然海`, both «Море Алых Цветов» (two entries instead of one with an alias). The `collision` queue item №26 was "kept" while the real fix is a merge.

(All of these were fixed by hand on 2026-12-15; the pipeline gap remains.)

