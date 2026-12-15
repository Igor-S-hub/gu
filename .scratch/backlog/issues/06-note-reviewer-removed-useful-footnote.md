# note_reviewer removed a footnote the reader needs (name change in the original)

Status: needs-triage
Type: task

## Problem

At boundary 0800 note_reviewer deleted the footnote in chapter 0800 (`volume 4/151.md`) that explained that the original switches one character's name from Чжоу Цянь to Чжоу Пин mid-scene. Without it the reader sees two people. The termbase keeps two entries for this (`周千`, `周平`), so the inconsistency is in the source, not the translation; the note is the only explanation.

Restored by hand on 2026-12-15.

## Proposal

Tell the note reviewer (role prompt in `roles/`) to keep notes that explain inconsistencies in the original (changed names, contradicting numbers), not only notes about meaning. Alternatively, mark such notes as protected when the translator writes them.
