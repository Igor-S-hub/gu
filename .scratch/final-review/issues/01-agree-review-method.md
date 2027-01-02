# Agree the review method

Type: grilling
Status: resolved

## Question

What is reviewed since the last manual review (95bde71, boundary 0850), how deep, in what order, and who decides?

## Answer

Settled with the user on 2027-01-02.

- **Order**: tail settled first, termbase included → arbiter, footnotes and zh-ru termbase review (read-only) → user decides → termbase edited → Russian-column reading → user decides → text edited in several passes → full proofread.
- **Arbiter** (reports 0900-2300, 767 verdicts). Checked in full: 22 changes with every chapter they touched, 5 rejected, 140 `local`, 159 objections answered `keep`. The other `keep` and the 187 `note` verdicts: a sample of about 20%, widened if it shows many errors.
- **`local` verdicts** were never applied by the code. None is applied before a reviewer checks it and the user approves.
- **Footnotes**: all note_reviewer decisions from the start of the project, plus the footnotes now in the text. Criterion: the one in `roles/note_reviewer.md`. Where the author plainly slipped (wrong or switched name) and the text makes it clear, correct the translation instead of keeping a footnote.
- **Termbase against Chinese**: 3658 entries added after 95bde71 and 1987 older ones. Entries the user has already reviewed are touched only when they conflict with these.
- **Termbase, Russian column alone**: the 3658 entries plus whatever the zh-ru stage changes. The user says the 1987 older ones were already read this way.
- **Place names**: generic word lowercase, every word of the name capitalized; rule added to `style.md`. Older entries are brought to it as well.
- **Tail 2301-2334**: arbiter and footnote work is done by session agents, not by the pipeline.
- **Text edits**: a script finds chapters and paragraphs by the zh term; editors cover headings and footnotes too, judge whether the edit fits each place, and return doubtful places to the user; a script then looks for leftovers.
- No separate quality sample: the full proofread replaces it.
