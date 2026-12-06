# 09: Оценщики пилота

**What to build:** prompts for the pilot comparison (gu-translation/10): an оценщик subagent reads one variant of the same глав with the оригинал and reports errors; the orchestrator merges two reports and lists diverging paragraphs for the human.

**Blocked by:** 02

**Status:** ready-for-agent

Requirements for the оценщик:
- **Input:** the оригинал and one translated variant of the same глав, `style.md`, the термбаза. Variants are labelled A/B so the оценщик does not know the recipe.
- **Errors by category:** смысл / род и обращения / термин / корявый русский; each with глава, paragraph, quote of the translation and, for смысл, what the оригинал says, explained in Russian — the human has no Chinese.
- **Also:** footnotes (needed / not, per `style.md`); for each флаг of the term check, ложный or настоящий.
- **Completion criterion:** every paragraph of every глава read; counts per category per глава.

Requirements for the orchestrator:
- Merge the two reports into a table per category and глава; list paragraphs where the variants differ in an error, with both translations quoted.
- Add expense per глава from `usage.jsonl` and the weekly `usedPercent`, the 2334-глав extrapolation and plot growth against the limit.
- No verdict on the winner: the human decides from the data.

- [ ] Both prompts exist; a dry comparison of two variants of one глава produces the merged table.
- [ ] Passes the shared requirements in the spec.
