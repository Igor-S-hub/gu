# note_reviewer changes a termbase term in the text

Status: ready-for-agent
Type: task

## Problem

At boundary 0850 (commit d656419) note_reviewer rewrote «сердцем горечи» to «сердцем несмирения» in vol4/158, line 77. The termbase (不甘之心) and line 137 of the same chapter kept «сердце горечи». «Несмирение» is also not a dictionary word.

Fixed by hand (now «непримиримое сердце»).

## Proposed solution

- note_reviewer may edit only footnotes and the sentence carrying the footnote mark, and must not alter termbase variants.
- Add a check that flags any termbase ru variant removed from a paragraph by note_reviewer.

## Acceptance

Test: a note_reviewer edit that removes or changes a termbase ru variant in a paragraph is flagged (or rejected); edits outside footnotes and the marked sentence are rejected.
