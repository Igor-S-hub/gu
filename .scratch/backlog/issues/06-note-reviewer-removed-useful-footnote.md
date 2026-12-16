# note_reviewer removed a footnote the reader needs (name change in the original)

Status: needs-triage
Type: task

## Problem

At boundary 0800 note_reviewer deleted the footnote in chapter 0800 (`volume 4/151.md`) that explained that the original switches one character's name from Чжоу Цянь to Чжоу Пин mid-scene. Without it the reader sees two people. The termbase keeps two entries for this (`周千`, `周平`), so the inconsistency is in the source, not the translation; the note is the only explanation.

Restored by hand on 2026-12-15.

## Proposal

Tell the note reviewer (role prompt in `roles/`) to keep notes that explain inconsistencies in the original (changed names, contradicting numbers), not only notes about meaning. Alternatively, mark such notes as protected when the translator writes them.

## Comments

2026-12-16: Regression at boundary 0850 (commit d656419). The Чжоу Цянь/Чжоу Пин footnote in vol4/151, restored in 652a710, was removed again. note_reviewer also removed the холм Цзэньду pun footnote (the text became opaque) and two footnotes flagging author name mistakes (Чанфань/Юйлян, Фан Юань/Фан Чжэн). The latter left a wrong name in the text; fixed by correcting the names.

Suggestion: note_reviewer must not remove footnotes that explain name changes, puns the sentence depends on, or source errors, unless it also fixes the text accordingly.
