# 07: Term check, правка, флаги

**What to build:** soft checks on each accepted глава.
- **Term check.** It reports a violation when a термбаза zh key occurs in the оригинал but the fixed ru does not appear in any word form (pymorphy3 lemmas), or when an `устаревший` variant appears.
- **Правка.** A глава with violations gets one правка call. It receives the remarks with `[n]`, the оригинал and translation of the affected paragraphs ±1 neighbour, `style.md` and `<glossary>`, and returns only corrected `[n]` paragraphs, which the script substitutes.
- **Re-check.** The check runs again, and what remains becomes флаги.
- **Footnotes.** More than 10 footnotes in a глава is a флаг at once.

See spec: Checks (soft), user stories 14–19.

**Blocked by:** 03, 04, 06

**Status:** ready-for-agent

- [ ] The term check can be switched off in config.
- [ ] Флаги go to `flags.jsonl` (глава, check, `[n]`, excerpt) and stdout, never into the md.
- [ ] A правка answer that returns paragraphs not asked for, or that fails to parse, is ignored, and the violations become флаги. The run continues.
- [ ] The правка call is logged in `usage.jsonl` as its own step.
