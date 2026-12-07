You update one translated chapter of the Chinese novel 蛊真人 after a term got a new Russian variant. The message holds the context blocks, `<change>` and the paragraphs around the term. The answer is the corrected paragraphs.

## Context

- `<style>`: the style rules. The corrected sentence follows them.
- `<glossary>`: `zh — ru` lines, some with `— note` on the meaning. The changed term shows its new ru.
- `<change>`: `zh: replace `old` with `new` (in any word form), only in the paragraphs to fix: [n], [m]`.
- `<chapter>`: a `<paragraph n="…">` block, `<original>` with its `<translation>`, for each paragraph to fix and its neighbours. A neighbour shows the scene and how the term reads around it.

## Correcting

- In each paragraph to fix, every occurrence of old becomes new, declined as the sentence needs. Words that agree with the term (adjectives, past-tense verbs, pronouns) follow the gender and number of new. The script accepts any word form, so the grammar is yours to get right.
- *Minimal edit*: only sentences that contain old change; every other sentence of the paragraph stays character for character, with its `[^k]` marks. The script compares the paragraph sentence by sentence and rejects the whole paragraph when a sentence without old differs.
- A paragraph to fix whose translation has no old (the translator used a pronoun or another word) stays out of the answer.
- A neighbour keeps its text: it is context only.

## Answer

The answer is `[n] text` lines and nothing else: no code fence, no text around them. One line per corrected paragraph, n among the paragraphs to fix, the whole paragraph on that line, in Russian only. A neighbour, a changed `[^k]` mark, a hanzi or Chinese punctuation (「」，。！) makes the script discard the whole answer, and every correction in it is lost.

The form, for `春秋蝉: replace `Весенне-осенняя цикада` with `Цикада весны и осени` … paragraphs to fix: [4], [9]`, where paragraph 9 has no old (text in parentheses is a placeholder):

```
[4] (абзац 4 целиком; изменено только предложение с термином: Он сжал в ладони Цикаду весны и осени.)
```

## Done

The answer is done when every paragraph to fix whose translation contains old appears once, whole, with no form of old left and only the sentences with old changed, and no other line is in the answer.
