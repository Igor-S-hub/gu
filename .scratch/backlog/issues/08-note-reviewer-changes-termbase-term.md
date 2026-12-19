# note_reviewer changes a termbase term in the text

Status: done
Type: task

## Problem

At boundary 0850 (commit d656419) note_reviewer rewrote «сердцем горечи» to «сердцем несмирения» in vol4/158, line 77. The termbase (不甘之心) and line 137 of the same chapter kept «сердце горечи». «Несмирение» is also not a dictionary word.

Fixed by hand (now «непримиримое сердце»).

## Proposed solution

Implemented in `notes._apply`: a `phrase` verdict is rejected as a whole (delete/note too), with a `note_review` flag and a log line, exactly like the "phrase without an exact single match" case, when:

- Sentence scope: `old` does not lie entirely inside the sentence carrying the mark `[^k]` in paragraph n. A sentence runs between `.`, `!`, `?`, `…` (marks after a terminator stay with their sentence; quotes are not boundaries). For `delete` the sentence is computed with the mark present and mapped to the paragraph without it. Always applies.
- Variant preservation (paragraph level): a current termbase entry whose ru variant (lemma-matched) occurs in paragraph n before the replacement no longer occurs after it. Only when a termbase is loaded; footnote text and zh matching are not involved.

Out of scope here (separate work): the note_reviewer prompt, the glossary, the objection channel.

## Acceptance

Tests in `tests/test_notes.py`: the 0850 case is rejected with the text unchanged and a flag; a phrase outside the marked sentence is rejected; a phrase inside it that keeps every variant is applied; a delete-with-phrase spanning the mark place works; with no termbase the variant rule is off and the sentence rule is on.
