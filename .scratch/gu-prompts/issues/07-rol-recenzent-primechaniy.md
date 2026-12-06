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

- [ ] The role file exists at the configured path with the output format by example.
- [ ] A run on footnotes from a глава with idioms gives one verdict per footnote, parsable by the script.
- [ ] Passes the shared requirements in the spec.

## Contract (as implemented)

Built by `gu_pipeline/prompt.py` `note_reviewer`, parsed and applied by `gu_pipeline/notes.py`. Example text shows the form only.

**Input:** one block per footnote added since the last run, numbered from 1:

```
<style.md text>

<note id="1" chapter="0012" n="7">
<original>(paragraph 7 of the оригинал; the zh phrase is in it)</original>
<translation>[7] (the translated paragraph with the mark [^k])</translation>
<text>(the footnote text)</text>
</note>
```

**Output** (nothing but the two blocks):

```
<verdicts>
1 | keep
2 | delete
3 | note | new note text
4 | phrase | old Russian phrase | new Russian phrase
</verdicts>
<log>
Русский журнал (goes into notes-review/NNNN.md).
</log>
```

- Each id at most once; no verdict means keep. `<log>` must not be empty. An unparseable answer is retried once, then the run stops.
- `delete` removes the mark and the definition; `note` replaces the whole note text.
- `phrase` replaces old by new in the paragraph holding the mark, only when old occurs there exactly once (outside marks); otherwise a флаг (`note_review`).
- A глава that fails the hard checks afterwards keeps its old text and gets a флаг.
