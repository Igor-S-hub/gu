# 01: Контракт «зеркала» — closing the gaps

**What to build:** a complete, exact I/O contract between the script and the model for the переводчик and the правка, encoded in the code and written, with examples, into the role tickets that need it. The role texts (03, 04, 05) and the parser then follow one source of truth. Today the contract leaves these open:
- **`<term_objections>` line format.** Ticket gu-translation/06 gives the content (zh, proposed ru, rationale with a quote) but no line form.
- **Aliases in `<new_terms>`.** "алиас: X" (06) has no place in `zh — ru — тип — примечание`; is an empty note allowed or omitted?
- **Context blocks on input.** Tags and order for the plot, character rows, `<glossary>`, the tail of the previous глава and the core terms, with the stable part first.
- **`id="NNNN"`.** Global (1–2334) or local number.
- **`<title>`.** Is the zh title given inside the глава block, and what the model returns there.
- **Footnotes.** Is `k` numbered per глава, are the labels `[^k]` only in paragraphs and definitions only in `<notes>`.
- **Where `style.md` goes.** In the role file or at the top of the message; the format must keep the stable prefix cacheable.
- **Правка.** Input form of remarks with `[n]` and the ±1 neighbours; output is `[n] …` paragraphs only, the neighbours are context.
- **Летописец.** Output form of the whole plot and of character-table changes (new rows, edits to existing rows), parsable without guessing.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Every item above has a decision written into the role tickets (03 переводчик with a worked example for a пачка of two глав, 04 правка, 05 летописец), and the code follows it.
- [x] Every format is exact: the parser can reject anything else, and no field depends on judgement to parse.
- [x] Affected `gu-pipeline` tickets (02, 03, 06, 07, 08) are updated where the decisions change them.

## Answer

The code is the source of truth; each role ticket carries its formats with an example (03–07; 06 and 07 got the formats that lived in the deleted docstrings). The spec's Mirror section only states the shared rules.

- **`<term_objections>`:** `zh — предлагаемый ru — обоснование`. zh must be a current key and ru must differ from the current one; otherwise the line is dropped with a флаг.
- **Aliases:** `X — алиас: zh` in `<new_terms>`, merged at once (gu-translation/06). An empty note is omitted (3 fields); a 4th field is non-empty.
- **Malformed lines** in `<notes>`, `<new_terms>` and `<term_objections>` (and a `[^k]` in `<title>`) are dropped and flagged. A broken skeleton still stops the run.
- **Context blocks:** `style.md`, `<glossary>` (core first), `<card>`, `<previous_chapter>` (now with `<original>`/`<translation>`), the глав. There is no task line at the end of the message.
- **`id`** is global, 4 digits. **`<title>`** holds the zh title on input and the translated text on output.
- **Footnotes:** `k` is per глава, marks only in paragraphs, definitions only in `<notes>`.
- **`style.md`** goes at the top of the message: role file + `style.md` is a stable prefix for each step.
- **Правка:** remarks are `[n] term_missing: zh — ru` / `[n] term_obsolete: старый → действующий`, followed by `<paragraph>` blocks for the remarked paragraphs and their ±1 neighbours. The answer is `[n]` lines only, a subset of the remarked paragraphs.
- **Летописец:** `<plot>` + `<characters>` rows, unchanged. A changed row comes back whole; rows are never deleted.
- Docstrings were removed across `gu_pipeline` and `tests`; comments stay only where they record a decision.
- The арбитр decisions «merge as alias» / «split collision» are `keep` / `change` on the candidate, which `merge` now adds to the термбаза as well as queueing (gu-prompts/06).
