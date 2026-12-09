# 07: Роль «рецензент примечаний»

**What to build:** the role file for the рецензент примечаний: every 50 accepted глав it gives a verdict on each new footnote. Whether the role is used at all is decided by the pilot.

**Blocked by:** 02

**Status:** ready-for-agent

Requirements (sources: gu-translation/08, gu-pipeline/10):
- **Input:** new footnotes, each with its source phrase in zh and the translated phrase.
- **Footnote standard** — from `style.md`: 1–2 sentences, the meaning of the image only, no historical "facts"; a stale idiom is translated by sense and needs no footnote.
- **Verdicts:** keep / delete / fix. Fix = the whole new footnote text. When deleting or fixing needs the phrase itself changed, a pair "exact old phrase → new phrase"; the script replaces only on exact match, otherwise флаг.
- **Output format** — exact and parsable; matches gu-pipeline/10.
- **Completion criterion:** every footnote has exactly one verdict.

- [x] The role file exists at the configured path with the output format by example.
- [x] A run on footnotes from a глава with idioms gives one verdict per footnote, parsable by the script.
- [x] Passes the shared requirements in the spec.

## Contract (as implemented)

Built by `gu_pipeline/prompt.py` `note_reviewer`, parsed and applied by `gu_pipeline/notes.py`. Example text shows the form only.

**Input:** one block per footnote added since the last run, numbered from 1:

```
<style.md text>

<note id="1" chapter="0012" n="7" mark="2">
<original>(paragraph 7 of the оригинал; the zh phrase is in it)</original>
<translation>[7] (the translated paragraph with the mark [^2])</translation>
<text>(the footnote text)</text>
</note>
```

**Output** (nothing but the two blocks):

```
<verdicts>
1 | keep
2 | delete
3 | delete
3 | phrase | old Russian phrase | new Russian phrase
4 | note | new note text
</verdicts>
<log>
Русский журнал (goes into notes-review/NNNN.md).
</log>
```

- One `<note>` per footnote, at its first mark; `mark` is its `k`, since a paragraph may hold several marks.
- Each id has at most one `keep` / `delete` / `note` line; no line means keep. A `phrase` line (at most one per id) comes only beside a `delete` or `note` of its id, as gu-translation/08 decided; a lone `phrase` or `keep` + `phrase` is unparseable. `<log>` must not be empty. An unparseable answer is retried once, then the run stops.
- `delete` removes the mark and the definition; `note` replaces the whole note text.
- `phrase` replaces old by new (both ё→е) in the paragraph holding the mark, only when old occurs there exactly once outside marks; a `delete` drops its mark before the search, so old may span it. Otherwise the whole verdict of that id is skipped with a флаг (`note_review`), so a footnote is never deleted beside a calque it explained.
- `note` text starting with `[^` is unparseable.
- After a phrase replacement the term check runs on the глава (when `term_check` is on); a term finding the replacement brought in becomes a флаг (`term_missing` / `term_obsolete`), the change stays.
- The report counts applied verdicts (`применено вердиктов`).
- A глава that fails the hard checks afterwards keeps its old text and gets a флаг.

## Answer

Role file `roles/note_reviewer.md`. Script fixes: the phrase pair had been implemented as a standalone fourth verdict, one line per id, so the main case (a worn idiom kept as a calque with a footnote: rewrite by sense and delete) could not be expressed; it now rides on `delete` / `note` as gu-translation/08 says, and gu-pipeline/10 and story 34 of its spec are updated. `<note>` got `mark`, one `<note>` per footnote. Review fixes: ё→е on old, a delete drops its mark before the phrase search, the term check after a phrase, `[^` rejected in a note text, Chinese punctuation named in the role, the report counts applied verdicts.

Run on `gpt-6.2-sol` (medium) with the final role text, real paragraphs of глав 32 and 161 and hand-written translations with five footnotes: 心怯三分 as a calque «на три доли оробел бы сердцем» with a note → `delete` + `phrase` to «уже бы заметно оробел»; 狐假虎威 with a note full of «Планы Сражающихся царств» history and a misread fable → `note`, history dropped and the fable corrected; 拔凉拔凉 rendered by sense with a needless note → `delete`; 井底之蛙 and 雾中看月, two marks in one paragraph → `keep` and `delete` (the sentence itself explains the fog). The answer parsed, one verdict per note, a Russian log entry per id.
