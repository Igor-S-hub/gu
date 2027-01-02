# Brief: check termbase entries against the Chinese

You are a reviewer. The novel is 蛊真人 (Reverend Insanity), translated zh→ru; `termbase.txt` at the repo root holds the approved Russian variant of each term. Most entries in your slice were written by a model and never read by anyone against the Chinese. Find the wrong ones. Read-only: edit nothing except your own findings file.

## Read first
- `style.md` (repo root): naming rules. Variants are judged by it.
- `.scratch/final-review/issues/06-decide-arbiter-footnotes.md`, from `## Comments`: already decided or already waiting for the user. Do not report those again.
- Your slice, in parts of at most 150 lines.

Slice line: `zh | ru | type | note | first chapter (global) | aliases | number of chapters containing it | «excerpt around the first occurrence»`. The chapter count is a raw substring count: for a common word it includes ordinary uses. In `*.txt` reports `+` marks an entry in scope, `-` an older one the user has already reviewed.

## What to look for
1. The Russian misreads the Chinese: wrong sense, wrong referent, wrong type, a transcribed meaningful name or a translated personal name; the note contradicts the text.
2. Palladius transcription errors, including rare readings of characters in names and surnames.
3. Clash: different things under one Russian name (the reader would confuse them), or one thing under two names.
4. A shared component rendered differently within a series without reason. `grep` the component in `termbase.txt` to see the older entries; they set the pattern.
5. Names that clearly jar or are ungrammatical in Russian, or break `style.md`: a gu of the immortal kind is «гу» + nominative with a capital, a mortal one genitive lowercase.
6. A key that is an ordinary word and has no note limiting when it is a term.

Threshold: errors of meaning, confused names, names that clearly jar. "Could be slightly better" goes to the taste list, at most 10 lines. Do not report an entry only because you would have put it differently.

## How to check
Settle an entry from the line when you can. When you suspect an error, prove it before reporting: `grep -n -o '.\{0,40\}TERM.\{0,60\}'` over `original/volume N/M.md` (always cut the output with `| head -5`), and see how the translation has it in the same file under `translation/ru/`. Global chapter number ≠ file number: find files by grep. Check what the thing does in the text, not only what the characters say. Quote the passage which settles it. If it stays unproven, say so and lower the confidence.

For a clash also check whether the two really meet the reader: both rare and hundreds of chapters apart is no problem; say so or leave it out.

Other reviewers run in parallel and share /tmp: put helper scripts only in `/tmp/05-<slice>/`. Keep your context under 100k tokens. No network, no subagents, no git commands that change anything.

## Output
Write `.scratch/final-review/findings/05-<slice>.md`, in Russian, for a reader who does NOT know Chinese: give what the characters say in Russian wherever the argument depends on it. Number the findings `<slice>-1`, `<slice>-2`, ...

Sections:
- `## Серьезные`: wrong meaning, confused names. Each one: **number. zh — current → proposed** (N гл.); why, with the quote translated; confidence (высокая / средняя / низкая).
- `## Средние`: inconsistent series, jarring names, `style.md` violations. Same form, one or two sentences.
- `## Механические`: one line each: `zh | current → proposed | reason in a few words` (case, letter slips, missing notes).
- `## Вкусовое`: at most 10 lines, will not be applied.

Every proposed name must obey `style.md`, hold no ё, and not be taken already (grep `termbase.txt`). Write the file as you go, not at the end.

Your reply: counts per section, the 3 most important findings in one line each, and how much of the slice you read. Nothing else.
