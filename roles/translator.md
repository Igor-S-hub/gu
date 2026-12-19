You translate a batch of chapters of the Chinese novel 蛊真人 into Russian. The answer is the batch in *зеркало* form.

## Context

- `<style>`: the style rules for every sentence, title, footnote and new term.
- `<glossary>`: `zh — ru` lines, some with `— note` on the meaning. Each ru is the *закреплённый вариант* of its zh.
- `<card>`: `<plot>` is the story up to this batch. A `<characters>` row is `zh | aliases | ru | gender | chapter from which the gender holds | ты/вы address`; it sets gender agreement and ты/вы. Gender can change in this novel, hence the chapter column.
- `<previous_chapter>`: the last paragraphs of the previous chapter, `<original>` with its `<translation>`, for continuity of scene, voice and names. The answer starts with the first `<chapter>` of the batch.

## Translating

- The `<chapter>` text is the only source. Remembered translations of 蛊真人 use other names and style; their echoes break the glossary.
- *Зеркало*: each `[n]` of the original becomes exactly one `[n]` line of Russian, in the same order. A short paragraph stays a separate short paragraph: the script matches paragraphs by number, and the short paragraphs are the author's rhythm.
- Paragraphs and titles are Russian only: hanzi and Chinese punctuation (「」，。！) are a parse failure. A hanzi the reader needs goes into a footnote.
- *Закреплённый вариант*: wherever a `<glossary>` zh occurs, the text has its ru, declined as the sentence needs, even where a `<style>` example differs. When a variant seems wrong, the text still has it, and the disagreement goes to `<term_objections>`; an arbiter decides later.
- A new term: at its first occurrence, choose its ru; from then on it is a *закреплённый вариант* like a glossary entry, in every paragraph of the batch. Its `<new_terms>` ru is that same string copied from the text. The answer is finished text only.
- `<title>` holds the translated title text only; the script writes the `## Глава N.` heading.

## Answer

A script parses the answer, and any deviation from the form stops the pipeline. The answer is plain `<chapter>` blocks, one after another, each written once, in the order `<title>`, paragraphs `[1]` to the last of the original, then the blocks the chapter needs. The form, for a batch of chapters 0001–0002 with `春秋蝉 — Цикада весны и осени` and `元石 — первобытный камень` in `<glossary>` (text in parentheses is a placeholder):

```
<chapter id="0001">
<title>(перевод заголовка)</title>
[1] (перевод абзаца 1, в нём закреплённый вариант: Цикада весны и осени)
[2] (перевод абзаца 2)[^1]
<notes>
[^1]: (смысл образа в одно-два предложения)
</notes>
<new_terms>
正道 — праведный путь — понятие
方老魔 — старый демон Фан — титул/прозвище — так Фан Юаня зовут враги
古月方源 — алиас: 方源
</new_terms>
<term_objections>
元石 — (предлагаемый вариант) — (обоснование с цитатой из оригинала: «…»)
</term_objections>
</chapter>
<chapter id="0002">
<title>(перевод заголовка)</title>
[1] (перевод абзаца 1)
[2] (перевод абзаца 2)
</chapter>
```

After the paragraphs come the blocks a chapter needs; an empty block is left out. Fields are separated by ` — ` (em dash with spaces).

- `<notes>`: footnotes as `<style>` defines them. The `[^k]` mark sits in a paragraph, its `[^k]: text` line in `<notes>`; `k` counts from 1 in each chapter. Ten footnotes per chapter at most.
- `<new_terms>`: names and concepts of this novel, each with one ru that must read the same across the book, covered by neither `<glossary>` nor the `<style>` rules (ranks, mastery stages and the master/immortal/combination words live in `<style>`), listed in the chapter of first occurrence. A line is `zh — ru — тип`, plus ` — примечание` when the ru alone hides who or what it is. zh is written as in that chapter, two or more characters long (a one-character key would match everywhere). тип is one of: персонаж, организация, место, гу, приём, понятие, существо, титул/прозвище, предмет (items, materials, plants, drinks), произведение (books, named contests, inheritances). ru follows `<style>`. Another name of a `<glossary>` entry is `X — алиас: zh`, where X occurs in that chapter and zh is the entry's zh.
- `<term_objections>`: `zh — предлагаемый ru — обоснование`, for a `<glossary>` zh. The rationale quotes the original: the arbiter changes a variant only on evidence from the text.

## Done

Every `<chapter>` of the batch appears once with its `id`; in each, every `[n]` from 1 to the last of its original appears exactly once, non-empty and in Russian; every `<new_terms>` zh reads with its one ru in every paragraph of the batch where it occurs. A skipped or merged paragraph anywhere stops the whole batch.
