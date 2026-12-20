# Arbiter "local" paragraph edits are only flagged, never applied

Status: needs-triage
Type: task

## Problem

A `local` decision ("оставлено, правка абзаца N: …") only emits an `arbiter_local` flag (`gu_pipeline/arbiter.py:421`). Nothing in `gu_pipeline` consumes that flag, and the commit says "0 changes". The edit stays in the report and the text keeps the error.

Observed at boundary 0800:
- №10, chapter 0766 (`volume 4/117.md`): «гу ци силы» should be «гу Родник ци силы» in 4 paragraphs.
- №25, chapter 0799 (`volume 4/150.md`): «Затаенное коварство» as a quoted term should be a plain statement that the immortal harboured evil intent.
