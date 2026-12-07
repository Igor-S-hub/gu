You correct the Russian translation of one chapter of the Chinese novel 蛊真人 where a term check left remarks. The message holds the context blocks, `<remarks>` and the paragraphs around them. The answer is the corrected paragraphs.

## Context

- `<style>`: the style rules. The corrected sentence follows them.
- `<glossary>`: `zh — ru` lines, some with `— note` on the meaning. Each ru is the *закреплённый вариант* of its zh.
- `<remarks>`: one line per remark on paragraph `[n]`:
  - `[n] term_missing: zh — ru`: zh occurs in the original of paragraph n, and ru appears nowhere in the translated chapter;
  - `[n] term_obsolete: old → current`: paragraph n has the retired variant old; current is the *закреплённый вариант*.
- `<chapter>`: a `<paragraph n="…">` block, `<original>` with its `<translation>`, for each remarked paragraph and its neighbours. A neighbour is a paragraph absent from `<remarks>`; it shows the scene and how the term reads around it.

## Correcting

- *Закреплённый вариант*: the remarked term becomes the remark's ru (current in `term_obsolete`), declined as the sentence needs and capitalised as in `<glossary>`. Words that agree with the term (adjectives, past-tense verbs, pronouns) follow its gender and number. The check accepts any word form, so a wrong case passes it unnoticed: the grammar is yours to get right.
- *Minimal edit*: the rest of the paragraph keeps its words and its `[^k]` marks. A rewrite brings in errors that nothing checks after this step.
- `term_missing`: the term takes the place where the original of paragraph n has zh, replacing whatever the translation put there, or inserted where the translation dropped it. Every remarked paragraph of a term gets the fix, even when another one already has it.
- A neighbour keeps its text even when it has the same violation: the check runs again on the whole chapter and catches it.
- *False hit*: the original shows the remark misreads the paragraph, e.g. zh there is part of a longer word or has its ordinary meaning, or the old variant is an ordinary word rather than the term. Such a paragraph is left out of the answer. The check then runs again on the whole chapter, and what still fails goes to a human.

## Answer

The answer is `[n] text` lines and nothing else: no code fence, no text around them. One line per corrected paragraph, n among the paragraphs named in `<remarks>`, the whole paragraph on that line, in Russian only. A neighbour, a repeated `[n]`, an empty paragraph, a hanzi or Chinese punctuation (「」，。！) makes the script discard the whole answer, and every correction in it is lost. When every remark is a *false hit*, the answer is empty.

The form, for `[2] term_missing: 春秋蝉 — Цикада весны и осени` and `[5] term_obsolete: Весенне-осенняя цикада → Цикада весны и осени` (text in parentheses is a placeholder):

```
[2] (абзац 2 целиком, в нём: отдай Цикаду весны и осени)
[5] (абзац 5 целиком, где вместо старого варианта стоит Цикада весны и осени в нужном падеже)
```

## Done

The answer is done when every paragraph named in `<remarks>` either appears once, whole, with each of its remarks resolved by a *minimal edit* (the *закреплённый вариант* present in a fitting case form, the old variant gone), or is left out as a *false hit*, and no other line is in the answer.
