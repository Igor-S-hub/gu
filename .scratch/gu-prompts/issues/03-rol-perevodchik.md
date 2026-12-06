# 03: Роль «переводчик»

**What to build:** the переводчик role file: it translates a пачка of глав given in mirror form and returns the same skeleton, with `<new_terms>` and `<term_objections>` per глава.

**Blocked by:** 01, 02

**Status:** ready-for-agent

Requirements (sources: gu-translation/02, 05, 06, 09; contract — 01):
- **Completion criterion:** every `[n]` of every глава of the пачка is translated, exactly once, non-empty, one output paragraph per input paragraph. Пачки reach ~20K hanzi on the pilot, so the criterion is per глава.
- **Paragraphs.** Russian only in paragraphs (hanzi only in footnotes); short paragraphs of the оригинал stay separate.
- **Context use.** The tail of the previous глава is context for continuity, not for translation. The plot and character rows give gender (with the глава it was established — it can change) and ты/вы.
- **Закреплённый вариант.** In the text the переводчик always writes the variant from `<glossary>`, in the needed case form. Disagreement goes to `<term_objections>` with a proposed ru and a rationale quoting the оригинал; the глава does not wait for it.
- **`<new_terms>`.** Only names and terms not in `<glossary>`, whose zh occurs in this глава, of two or more characters, with a type from the fixed list (персонаж, организация, место, гу, приём, ступень/понятие, существо, титул/прозвище, прочее); ru follows `style.md`; aliases as defined in 01.
- **Footnotes** — per `style.md`; more than 10 in a глава is a флаг, so footnotes go only where the image is unclear without one.
- **`<title>`** — the translated title text only; the script sets the heading.
- **Translation only from the оригинал**; knowledge of existing translations of the novel is not a source.

- [ ] The role file exists at the path the config names and follows the contract of 01 by example, without restating `style.md`.
- [ ] `--dry-run` (or `codex debug prompt-input`) shows the role, `style.md` and the context blocks in the order of 01.
- [ ] A run on volume 1, глава 1 passes the hard checks.
- [ ] Passes the shared requirements in the spec.

## Contract

The script builds the message and parses the answer (`gu_pipeline/prompt.py` `translator`, `gu_pipeline/mirror.py` `parse`, `gu_pipeline/termbase.py`). The role describes the answer form by example. The example text shows the form only; it is not a proofread translation.

**Input** (user message; the stable part first, so the cache prefix is reused: `style.md`, then the core lines of `<glossary>`):

```
<style.md text>

<glossary>
方源 — Фан Юань
春秋蝉 — Весенне-осенняя цикада — гу, ключ сюжета
</glossary>

<card>
<plot>
Фан Юань окружён праведными школами на горе …
</plot>
<characters>
方源 |  | Фан Юань | муж | 1 | ты — всем
</characters>
</card>

<previous_chapter>
<original>
(last 2 paragraphs of the previous глава, zh)
</original>
<translation>
(their committed translation, footnotes stripped)
</translation>
</previous_chapter>

<chapter id="0001">
<title>纵身亡魔心仍不悔</title>
[1] “方源，乖乖地交出春秋蝉，我给你个痛快！”
[2] “方老魔，你不要妄图反抗了……”
</chapter>
<chapter id="0002">
<title>逆光阴五百年觉悟</title>
[1] 传说中，这个世界存在着一条光阴之河……
[2] 对这个传闻，世人众说纷纭。
</chapter>
```

- `<glossary>`: the core first, then the terms found in the пачка; `zh — ru`, plus ` — note` only where the termbase entry has one. Absent when empty.
- `<card>`: `<plot>` and the `<characters>` rows of characters found in the пачка (`zh | aliases | ru | gender | gender chapter | address`, gender chapter is a global глава number). Absent when both are empty; each part absent when empty.
- `<previous_chapter>`: absent for the first глава of the novel.
- `id` is the global глава number, 4 digits (`0001`–`2334`). `<title>` holds the zh title without `第N节：`. Paragraphs are numbered from 1 per глава.

**Output** (nothing but the глава blocks; no code fence, no text around them):

```
<chapter id="0001">
<title>Даже в смерти сердце демона не раскаивается</title>
[1] — Фан Юань, отдай Весенне-осеннюю цикаду, и я подарю тебе быструю смерть!
[2] — Старый демон Фан, не надейся вырваться[^1]…
<notes>
[^1]: Пояснение образа в одно-два предложения.
</notes>
<new_terms>
正道 — праведный путь — ступень/понятие
方老魔 — старый демон Фан — титул/прозвище — так зовут Фан Юаня враги
古月方源 — алиас: 方源
</new_terms>
<term_objections>
春秋蝉 — Цикада весны и осени — «春秋» здесь «годы, время»: «利用春秋蝉的力量，就能逆流而上»
</term_objections>
</chapter>
<chapter id="0002">
<title>Пятьсот лет назад против течения времени</title>
[1] Говорят, в этом мире течёт Река времени …
[2] Об этом слухе люди судят по-разному.
</chapter>
```

Rules the parser enforces:
- **Skeleton (a violation stops the run, hard check).** Every глава of the пачка once, with its `id`. `<title>`: non-empty, no CJK. Each `[n]` exactly once, on one line, non-empty, no CJK characters or CJK punctuation. Paragraphs come first, then the optional blocks, each at most once, omitted when empty. Unknown tags and stray lines are parse failures.
- **`<title>`:** the translated title text only; the script writes `## Глава N. <title>`. A `[^k]` mark in the title is removed and flagged (`bad_note`).
- **`<notes>`:** one line `[^k]: text` per footnote; `k` numbered per глава; marks `[^k]` only in paragraphs. A malformed line or a repeated `k` is dropped and flagged (`bad_note`). Orphan marks and definitions are removed silently, footnotes renumbered `[^1]…`. Footnote text may contain hanzi. More than 10 footnotes in a глава is a флаг (`footnotes_many`).
- **`<new_terms>`:** fields separated by ` — ` (em dash with spaces):
  - a term: `zh — ru — тип` or `zh — ru — тип — примечание`; an empty note is omitted, never left as a trailing ` — `; the note may contain dashes;
  - an alias of a termbase entry: `X — алиас: zh`, where zh is the entry's zh or one of its aliases;
  - any other line is dropped and flagged (`bad_term_line`).
  - Dropped silently (story 22): zh absent from this глава's оригинал, zh of one character, type outside the list (персонаж, организация, место, гу, приём, ступень/понятие, существо, титул/прозвище, прочее), zh already a key. A new zh whose ru is taken goes to the арбитр queue.
  - An alias is merged into the entry at once when zh is a current key, X occurs in this глава's оригинал, has 2+ characters and is not yet a key; otherwise it is dropped silently.
- **`<term_objections>`:** `zh — предлагаемый ru — обоснование` (the rationale may contain dashes and should quote the оригинал). zh must be a current termbase key and the ru must differ from the current one; otherwise the line is dropped and flagged (`bad_objection_line`). Valid lines go to the арбитр queue; the глава does not wait.
- Terms, aliases and objections are merged only when the пачка is accepted.
