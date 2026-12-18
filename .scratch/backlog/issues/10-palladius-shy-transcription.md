# New name transcribed against Palladius: «Сун Ишы»

Status: needs-triage
Type: task

## Problem

The translator invented «Сун Ишы» for 宋亦诗 (vol 4/244, global 894), and the name went into `termbase.txt:4135` and `card-characters.txt`. It now appears in vol 4/244–247 (67 occurrences). In Palladius, 诗 is «ши»: the termbase already has 沈亦诗 → «Шэнь Иши» (entry 892), one chapter earlier. «шы» is not a Palladius syllable at all.

## Root cause

- `style.md` says only "Палладий" and gives no syllable table. The translator relies on its own knowledge of the system, and here that knowledge was wrong.
- The glossary only reaches the prompt for zh keys found in the batch text (`termbase.glossary(text, core)`). 沈亦诗 did not occur in 894–896, so the model never saw «Иши» for the same given name.
- New terms go into the termbase unchecked. Nothing validates that a персонаж/место ru is made of Palladius syllables.

## Proposed solution

- Validate new names (персонаж, место, организация): split the ru into syllables and check them against a Palladius syllable list. Flag the term on failure, or queue it for the arbiter.
- Optionally, when a new zh name shares a given name with an existing entry (亦诗), show that entry in the prompt.
- Rename «Сун Ишы» to «Сун Иши» in the termbase, the card and vol 4/244–247.

## Acceptance

- Test: new term `宋亦诗 — Сун Ишы — персонаж` is flagged, and `宋亦诗 — Сун Иши — персонаж` passes.
- No «Ишы» left in `termbase.txt`, `card-characters.txt` or `translation/`.
