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

- [x] Both prompts exist; a dry comparison of two variants of one глава produces the merged table.
- [x] Passes the shared requirements in the spec.

## Comments

### Agent: implementation

- `roles/pilot-evaluator.md` (оценщик subagent) and `roles/pilot-orchestrator.md` (Claude Code session), as in ticket 08: tools allowed, Claude Code subscription, not Codex quota.
- Mechanics in code, judgement in the models: `python3 -m gu_pipeline pilot-pack` (`gu_pipeline/pilot.py`) writes one file per глава for each variant under the blind labels A/B (original and translation paired by `[n]`, the termbase entries found in the глава, the term-check flags from `flags.jsonl`), and `expense.md`: tokens and weekly / 5-hour `usedPercent` deltas per глава (a пачка shared out by hanzi; probes skipped; a delta across a reset or a pause > 10 min is left uncounted and reported), the extrapolation to the novel by hanzi against `limit_threshold`, and plot size after each `card-plot.txt` commit. `pilot-merge` checks the reports (every глава, `Прочитано абзацев: M из M`, every flag answered, known categories) and writes `merged.md`; `COMPLETE` is the completion criterion.
- A variant is a worktree root of its branch: `usage.jsonl` and `flags.jsonl` are untracked, so two variants in one working tree would mix them.
- Deviation: counts per category are computed by `pilot-merge` from the error lines, not written by the оценщик (one source of truth).
- Dry run: глава 1 translated by two Claude subagents (stand-ins for the variants), two оценщики, `pilot-merge` → `COMPLETE`; 34 diverging places, 6 flags judged. Expense was empty there (no `usage.jsonl`); its arithmetic is covered by `tests/test_pilot.py`.
