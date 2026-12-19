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

## Follow-up

The prompt side of this issue, decided with the user:

- note_reviewer gets a `<glossary>` block per note: the termbase entries whose zh or alias occurs in the `<original>` paragraph n (same builder as `pravka`, no volume core). No block when `term_check` is off. Every ru in it is a *закреплённый вариант*.
- New verdict line `id | objection | zh | proposed ru | rationale`, only beside a `note` verdict of its id that has no `phrase` line, at most one per zh; the rationale may contain `|`. A malformed or misplaced objection line becomes a `bad_objection_line` flag and the rest of the answer is processed normally. `run_boundary` validates it with `termbase.objection_problem` and appends accepted ones to `arbiter-queue.txt` in the translator's format (committed with the boundary report); an invalid one becomes a `bad_objection_line` flag. Implemented in code and tests.
- Still open: `roles/note_reviewer.md` (describe `<glossary>`, the branch "a закреплённый вариант itself misreads the zh: `note` only plus `objection`", phrase kept inside the marked sentence with the variants as written, the objection line in the answer form and the done criterion). The text is written together with the user.
