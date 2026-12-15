# note_reviewer rewrites chapter heading with the global number

Status: needs-triage
Type: bug

## Problem

Commit `ba320e4` (note_reviewer, boundary 0800) changed the heading of every chapter it touched from the local to the global number:

| file | before | after |
|---|---|---|
| volume 4/98.md | Глава 98 | Глава 747 |
| volume 4/115.md | Глава 115 | Глава 764 |
| volume 4/139.md | Глава 139 | Глава 788 |
| volume 4/151.md | Глава 151 | Глава 800 |
| volume 4/153.md | Глава 153 | Глава 802 |

All other chapters use the local number (= file name). Fixed by hand on 2026-12-15.

`gu_pipeline/notes.py:160` calls `mechanics.render_md(ch.number, parsed)`, which looks right if `ch.number` is local (`corpus.py:13`). So either `ch` here was built with the global number, or the commit was made by an older version (`notes.py` last changed in `6f7e219`). Reproduce before fixing.

## Acceptance

- Test: note_reviewer on a chapter with `number != global_number` keeps `## Глава {number}.`
- A hard check that the heading number equals the file name would catch this class of bug in every stage.
