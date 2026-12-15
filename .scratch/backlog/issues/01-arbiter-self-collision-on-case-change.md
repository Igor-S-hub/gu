# Arbiter rejects a case-only change of a term as "variant taken by another entry"

Status: ready-for-agent
Type: task

## Problem

`gu_pipeline/arbiter.py` `_reject` (around line 256) checks whether the new variant is already used:

```python
if any(termbase.ru_key(e.ru) == termbase.ru_key(d.ru) and e.status == termbase.CURRENT for e in tb.entries):
```

`ru_key` folds case and ё (`termbase.py:243`), and the loop does not exclude `cur` (the entry being changed). A decision that only changes capitalisation collides with its own entry.

Observed at boundary 0800, item №15: `竹君子` «бамбуковый благородник» → «Бамбуковый благородник» was rejected with "вариант 'Бамбуковый благородник' уже занят другой записью".

## Acceptance

- The check skips `cur` (`e is not cur`).
- Test: a case-only change of an entry is accepted; a change to a variant held by a different entry is still rejected.
