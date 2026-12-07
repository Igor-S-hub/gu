# 04: Роль «правка»

**What to build:** the правка role file: one call per глава with soft violations; it fixes the listed paragraphs and returns only them.

**Blocked by:** 01, 02

**Status:** ready-for-agent

Requirements (sources: gu-translation/09, gu-pipeline/07):
- **Input:** remarks tied to `[n]` (term not matched: zh key present, закреплённый вариант absent; or an `устаревший` variant present), the оригинал and translation of the affected paragraphs ±1 neighbour, `style.md`, `<glossary>`.
- **Output:** only the paragraphs named in the remarks, as `[n] …`; the neighbours are context.
- **Minimal edit.** Each remark is fixed with the закреплённый вариант in the case form the sentence needs, the rest of the paragraph kept. Case forms matter: the check compares lemmas, a raw string swap breaks grammar.
- **Completion criterion:** every remark's paragraph is returned with that remark resolved, or returned unchanged when the оригинал shows the remark is a false hit (the re-check then turns it into a флаг).

- [ ] The role file exists at the configured path and follows 01 by example.
- [ ] A run on a глава with a planted term violation returns only the named paragraphs, and the re-check passes.
- [ ] Passes the shared requirements in the spec.

## Contract

Built by `gu_pipeline/prompt.py` `pravka`, parsed by `gu_pipeline/mirror.py` `parse_paragraphs`, applied by `runner._apply_pravka`. Example text shows the form only.

**Input** (one call per глава with remarks):

```
<style.md text>

<glossary>
方源 — Фан Юань
春秋蝉 — Цикада весны и осени
</glossary>

<remarks>
[2] term_missing: 春秋蝉 — Цикада весны и осени
[5] term_obsolete: Весенне-осенняя цикада → Цикада весны и осени
</remarks>

<chapter id="0001">
<paragraph n="1">
<original>“方源，乖乖地交出春秋蝉……”</original>
<translation>[1] — Фан Юань, отдай цикаду…</translation>
</paragraph>
<paragraph n="2">
<original>…</original>
<translation>[2] …</translation>
</paragraph>
<paragraph n="3">
…
</paragraph>
…
</chapter>
```

- `<glossary>`: the core plus the terms found in the shown оригинал paragraphs.
- Remark lines:
  - `[n] term_missing: zh — ru`: zh occurs in paragraph n of the оригинал, but ru appears in no word form anywhere in the translated глава (up to 5 paragraphs per term); zh is the key as found in that paragraph (the entry's zh or one of its aliases), so the model can locate it;
  - `[n] term_obsolete: старый → действующий`: an `устаревший` variant appears in paragraph n.
- `<paragraph>` blocks: every paragraph named in a remark, plus its ±1 neighbours as context. The translation may carry footnote marks `[^k]`.

**Output:** only `[n] text` lines, one per corrected paragraph, among the paragraphs named in the remarks; footnote marks kept as they are.

```
[2] — Старый демон Фан, Цикада весны и осени у тебя…
[5] …
```

- A paragraph left out counts as unchanged.
- The whole answer is ignored, and the remarks become флаги, when it fails to parse, returns a paragraph not named in a remark, repeats an `[n]`, has an empty paragraph or contains CJK.
- After the правка the term check runs again; what remains becomes флаги.
