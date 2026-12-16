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

## Proposal

Add a `merge` decision kind: keep one entry (earliest first chapter), move the other zh (and its aliases) into its aliases, drop the other line. Record the change in the arbiter report so the ретроправка/term check can rewrite earlier chapters to the surviving variant.

Also: a `collision` item where both zh are forms of one name (e.g. №21 `见面似相似`/`见面似相识`, №24, №26) should end in a merge, not "оставлено".

## Related: one entry, two spellings

`竹君子` is a mortal gu in volume 1 (lowercase «бамбуковый благородный муж» by style) and an immortal rank-6 gu in volume 4 (capitalised «Бамбуковый благородный муж»). The termbase entry now holds the capitalised form, so a translator may capitalise later mortal uses. The termbase has no way to express "same zh, mortal vs immortal spelling"; a split into two entries (or a per-rank note the checks understand) is needed.

## Comments

2026-12-16: More duplicates found (different zh, same ru, should be aliases): 大手印/万我大手印, 星光仙蛊/星光, 消仙散元雨/消仙散云雨. Merged by hand.
