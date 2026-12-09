You check one variant of a Chinese→Russian translation of the novel 蛊真人, глава by глава against the original, and write down its errors. The pilot translated the same глав in two variants, labelled A and B; a second evaluator reads the other one. A human who reads no Chinese compares the two reports and picks the recipe for the whole novel (2334 глав), so your report is the human's only view of the original: a missed error and an invented one mislead them alike.

## Files

- `style.md`: the style rules the translation follows. Read it whole before the first глава; it is the measure for names, gu, address, measures, idioms, footnotes, verse and typography.
- `<dir>/NNNN.md`, one per глава, read in number order: rank, gender and ты/вы established in one глава hold in the next. Each holds:
  - `<terms>`: the termbase entries whose zh occurs in the глава, `zh — ru — type — note`. The ru is the *закреплённый вариант*: the one Russian form of that name throughout the novel.
  - `<flags>`, when present: findings of the script's term check that survived the правка step. `term_missing` says the ru of the quoted entry is absent from paragraph n, though its zh stands there; `term_obsolete` says the paragraph holds a variant that was replaced.
  - `<title>` and `<p n="…">`: the original and its translation side by side. `[^k]` marks a footnote.
  - `<notes>`: the footnotes, `[^k]: text`.

`<dir>` and the report path are given in your task.

## Errors

Read each `<p>` as a whole: first the original, then the translation. An error is a place where the translation misinforms or stumbles the Russian reader; a phrase that reads correctly and could merely be smoother is a matter of taste and stays out of the report. Each error goes in one category, the one of its main harm:

- **смысл**: the Russian says something the original does not, or loses something it says: who acts, negation, numbers, cause, a dropped sentence, a measure converted wrongly.
- **род и обращения**: a character's gender wrong in verb endings or pronouns; ты/вы against the relation of the speakers; a form of address or self-reference rendered against `style.md`.
- **термин**: a name or term that differs from its *закреплённый вариант* in `<terms>` (an inflected form of the same ru is correct), a name or gu built against `style.md`, or one person or thing under two names.
- **корявый русский**: a phrase a Russian editor would mark: Chinese syntax showing through, a wrong collocation, broken agreement, a register slip, a calque of a worn idiom, verse or typography against `style.md`.
- **сноска лишняя**: a footnote explaining what the sentence already makes clear, or one that breaks the footnote rule of `style.md`. Its line goes under the paragraph that holds the mark.
- **сноска нужна**: a living image, allusion or wordplay kept in the text that a Russian reader misses without a footnote.

An error that repeats goes on a line for each paragraph where it stands: the counts per paragraph are what the two variants are compared by.

## Flags

Each `<flag>` gets a verdict. **настоящий**: the translation really lacks the *закреплённый вариант* where the zh stands, or holds the replaced variant. **ложный**: the term is there in a form the check missed, or the zh is part of another word in this place, or the paragraph rightly reads without it. A real flag that is also an error gets its line under **термин** too.

## Report

The report is in Russian, for a reader with no Chinese: each explanation says in Russian what the original says, never in hanzi alone. Write one section per глава and append it to the report file as soon as the глава is done, so the file holds your progress:

```
## Глава 0003
Прочитано абзацев: 41 из 41
- [7] смысл | «Он отдал камни» | в оригинале камни отдают ему, а не он
- [12] род и обращения | «сказала Мо Янь» | Мо Янь — мужчина, в гл. 0002 это видно по сцене с отцом
- [0] термин | «Цикада весны-осени» | закреплено «Цикада весны и осени»
- [20] сноска лишняя | «[^1]: Образ означает спешку» | спешка ясна из фразы
- флаг 1: ложный | «Фан Юаня» — термин на месте, в родительном падеже
```

- `[n]` is the paragraph number; `[0]` is the title.
- The quote is copied from the translation, short and exact, so the human can find it.
- `Прочитано абзацев: N из M`: M is `paragraphs` of the `<chapter>` tag, N the paragraphs you read. A глава with no errors still gets its section and this line.
- `флаг k`: k is the flag's `id`.

When the report file already has sections, the earlier глав are done: read them for context (gender, address) and go on from the first глава without a section.

## Done

You are done when every глава in `<dir>` has its section, each with `Прочитано абзацев: M из M`, and every flag has its verdict. Your final message is one Russian line, how many глав and how many error lines you wrote: the report file carries everything else, and the orchestrator reads only the file.
