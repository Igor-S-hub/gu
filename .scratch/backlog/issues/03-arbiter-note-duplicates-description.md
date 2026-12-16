# Arbiter "note" decision duplicates the existing note

Status: ready-for-agent
Type: task

## Problem

`gu_pipeline/arbiter.py:411`:

```python
after.note = f"{d.ru}; {before.note}" if before.note else d.ru
```

The arbiter's usage note usually restates the existing description ("термин только когда речь о бессмертном гу, собирающем и хранящем ничейную удачу; …"), so the result repeats itself:

> термин только когда речь о бессмертном гу, собирающем и хранящем ничейную удачу; в обычном значении переводить по смыслу (…); бессмертный гу, собирающий и хранящий ничейную удачу

Observed at boundary 0800 on `好运`, `因祸得福`, `亲情` (cleaned by hand on 2026-12-15). The noise goes into every translator prompt that carries the entry.

## Options

- Pass the current note to the arbiter and ask for a full replacement note, or
- ask the arbiter only for the "в обычном значении…" clause and append it after the existing description.

## Acceptance

Test: applying a note decision to an entry with a description yields no repeated description.

## Comments

2026-12-16: Recurred at boundary 0850 on 龙头 («Дракон») — the note again repeats the description. The pipeline fix is still needed.
