# 06: Роли «арбитр» и «ретроправка»

**What to build:** two role files for the periodic step: the арбитр decides the termbase queue every 50 accepted глав; the ретроправка fixes sentences in глав affected by a changed variant.

**Blocked by:** 02

**Status:** ready-for-agent

Requirements for the арбитр (sources: gu-translation/06, 07; gu-pipeline/09):
- **Input:** queue items with excerpts the script pulls from the оригинал and translation: objections (zh, proposed ru, rationale with a quote), ru collisions (two zh, one ru), suspected aliases.
- **Default — keep the закреплённый вариант.** A change needs a rationale from the text (a meaning the current variant misreads, a real collision), not taste. Expected: tens of changes per novel.
- **Decisions:** per item, one of a fixed set (keep / change ru to X / merge as alias / split collision with new ru), each with the termbase fields it changes. ru follows `style.md`; the арбитр does not touch style.
- **Log:** in Russian, one entry per decision, written so that the human (no Chinese) can veto the Russian sound.
- **Output format** — exact and parsable; this ticket defines it and updates gu-pipeline/09 if needed.
- **Completion criterion:** every queue item has exactly one decision and one log entry.

Requirements for the ретроправка:
- **Input:** sentences of one глава containing the term (old variant), their оригинал, old and new variant.
- **Output:** each sentence rewritten with the new variant in the right case form, the rest kept; the form lets the script replace by exact match.
- **Completion criterion:** every given sentence is returned, none with the old variant.

- [x] Both role files exist at the configured paths with their output formats defined by example.
- [x] A run on a hand-made queue (one objection to keep, one change, one alias) gives the expected decisions and a Russian log.
- [x] Passes the shared requirements in the spec.

## Contract (as implemented)

Built by `gu_pipeline/prompt.py` `arbiter` / `retropravka`, parsed and applied by `gu_pipeline/arbiter.py`. Example text shows the form only.

**Арбитр input:**

```
<style.md text>

<item id="1" chapter="0037" kind="objection">
春秋蝉 — Цикада весны и осени — «春秋» здесь «годы, время»: «…»
current: 春秋蝉 — Весенне-осенняя цикада
<excerpt n="4">
<original>…</original>
<translation>…</translation>
</excerpt>
</item>
<item id="2" chapter="0041" kind="alias">
古月方源 — Фан Юань (suspected alias of 方源)
current: 古月方源 — Фан Юань
…
</item>
<item id="3" chapter="0045" kind="collision">
方圆 — Фан Юань (ru already used for 方源)
current: 方圆 — Фан Юань — персонаж
taken: 方源 — Фан Юань — персонаж
<excerpt n="12">…</excerpt>
<excerpt of="方源" chapter="0001" n="3">…</excerpt>
…
</item>
```

- Kinds: `objection` (from `<term_objections>`), `alias` (a new zh with a taken ru, overlapping a key of that entry), `collision` (a new zh with a taken ru, no overlap).
- Up to 3 excerpts per item: the paragraphs of the item's глава whose оригинал contains the zh (or an alias).
- `current:` and `taken:` lines are `zh — ru — тип[ — примечание]`, with ` (устаревший)` on an old entry. An alias or collision also gets `taken:` (entry X) and up to 2 excerpts of X from the first translated глава where X occurs without the item's zh (`arbiter._taken`), so that the арбитр can compare the two referents.

**Арбитр output** (nothing but the two blocks):

```
<decisions>
1 | keep
3 | change | 方圆 | (новое имя)
</decisions>
<log>
Русский журнал: что решено и почему (goes into arbiter/NNNN.md).
</log>
```

- Each id at most once; an item without a decision keeps the закреплённый вариант. `<decisions>` may be empty; `<log>` must not be. An unparseable answer is retried once, then the run stops with the queue intact.
- `change | zh | new ru` is rejected (noted in the report, nothing changes) when zh has no current entry, the new ru is empty, contains `|`, equals the current one or is taken by another current entry, or zh was already changed in this run.
- An applied change makes the old entry `устаревший`, adds a new current entry and runs a ретроправка on every translated глава whose оригинал contains the zh or an alias.
- «Merge as alias» and «split collision with new ru» need no line form of their own: a candidate with a taken ru is added to the термбаза and queued (`termbase.merge`, restored per gu-translation/06; it had been queue-only since 8d1e889). `keep` then leaves two entries, different zh, one ru (the alias); `change | zh | new ru` on the candidate splits a collision. gu-pipeline/09 needs no change.

**Ретроправка input:**

```
<style.md text>

<glossary>
…
</glossary>

<change>
春秋蝉: replace `Весенне-осенняя цикада` with `Цикада весны и осени` (in any word form), only in the paragraphs to fix: [4], [9]
</change>

<chapter id="0037">
<paragraph n="3">
<original>…</original>
<translation>[3] …</translation>
</paragraph>
<paragraph n="4">
…
</paragraph>
…
</chapter>
```

The paragraphs to fix are those whose оригинал contains the term, each shown with its ±1 neighbours.

**Ретроправка output:** only `[n] text` lines, among the paragraphs to fix (the same form as the правка). Applied per paragraph, not per sentence (this differs from the requirement above).
- The whole answer is ignored and flagged (`retropravka`) when it fails to parse, touches other paragraphs, brings CJK or changes the footnote marks.
- A paragraph is rejected and flagged when a sentence without the old variant changed.
- An empty answer is valid: no paragraph to fix had the old variant.
- Leftovers of the old variant become флаги (`term_obsolete`), in paragraphs and in footnotes; the ретроправка does not see footnotes, so a leftover there is only flagged.

## Answer

Role files `roles/arbiter.md` and `roles/retropravka.md`. The examples carry placeholders where a content sample would be an unproofread zh→ru claim. A ru that breaks a `<style>` rule counts as evidence for a change (古月方源 shares «Фан Юань» with 方源, but `<style>` gives the clan name). Review fixes in the script: an alias or collision item shows entry X with its excerpts (`taken:`); an empty ретроправка answer is valid; an old variant left in a footnote becomes a флаг.

Run on `gpt-6.2-sol` with the final role texts, real volume 1 paragraphs and hand-written translations:
- арбитр (medium), 4 items: objection 元石 on taste → keep; objection 春秋蝉 → change to «Цикада весны и осени»; alias 古月方源 → change to «Гуюэ Фан Юань»; collision 古月寨 / 古月山寨, one village → keep, comparing the excerpts of both. The answer parsed, and the log names old and new ru and the reason in Russian for every item.
- ретроправка (low): the term in two sentences in two cases, both replaced and declined, the rest unchanged; 古月方源 → «Гуюэ Фан Юань» in a paragraph that also has 方源 «Фан Юань»: only the 古月方源 occurrence changed.
