# Arbiter "local" paragraph edits are only flagged, never applied

Status: needs-triage
Type: task

## Problem

A `local` decision ("оставлено, правка абзаца N: …") only emits an `arbiter_local` flag (`gu_pipeline/arbiter.py:421`). Nothing in `gu_pipeline` consumes that flag, and the commit says "0 changes". The edit stays in the report and the text keeps the error.

Observed at boundary 0800:
- №10, chapter 0766 (`volume 4/117.md`): «гу ци силы» should be «гу Родник ци силы» in 4 paragraphs.
- №25, chapter 0799 (`volume 4/150.md`): «Затаенное коварство» as a quoted term should be a plain statement that the immortal harboured evil intent.

(Both fixed by hand on 2026-12-15.)

## To decide

Either apply local edits automatically (one LLM call per paragraph, like note_reviewer's phrase replacement, with hard checks), or make `arbiter_local` a blocking item in a human queue. The report also only mentions one paragraph while the same fix was needed in 4 paragraphs of the chapter.

## Comments

2026-12-16: Recurred at boundary 0850: the local edit for ch. 846 (vol4/197, paragraph 67, «гу Дитя крови» -> «гу Дитя бога крови») was not applied. Fixed by hand.
