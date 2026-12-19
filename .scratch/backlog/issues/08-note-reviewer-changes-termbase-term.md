# note_reviewer changes a termbase term in the text

Status: resolved
Type: task

## Problem

At boundary 0850 (commit d656419) note_reviewer rewrote «сердцем горечи» to «сердцем несмирения» in vol4/158, line 77. The termbase (不甘之心) and line 137 of the same chapter kept «сердце горечи». «Несмирение» is also not a dictionary word.

Fixed by hand (now «непримиримое сердце»).

## Proposed solution

- note_reviewer may edit only footnotes and the sentence carrying the footnote mark, and must not alter termbase variants.
- Add a check that flags any termbase ru variant removed from a paragraph by note_reviewer.

## Acceptance

Test: a note_reviewer edit that removes or changes a termbase ru variant in a paragraph is flagged (or rejected); edits outside footnotes and the marked sentence are rejected.


## Answer

Implemented in `notes._apply`: a `phrase` verdict is rejected as a whole (delete/note too), with a `note_review` flag and a log line, when:

- Sentence scope: `old` does not lie entirely inside the sentence carrying the mark `[^k]` in paragraph n (for `delete`, computed with the mark present and mapped to the paragraph without it). Always applies.
- Variant preservation (paragraph level): a current termbase ru variant (lemma-matched) occurs fewer times in paragraph n after the replacement than before, so losing one of several occurrences is caught. Only when a termbase is loaded.

The note_reviewer prompt, the glossary and the objection channel are separate work, tracked in a later issue.
