# 07: Term check, правка, флаги

**What to build:** soft checks on each accepted глава.
- **Term check.** It reports a violation when a термбаза zh key occurs in the оригинал but the fixed ru does not appear in any word form (pymorphy3 lemmas), or when an `устаревший` variant appears.
- **Правка.** A глава with violations gets one правка call. It receives the remarks with `[n]`, the оригинал and translation of the affected paragraphs ±1 neighbour, `style.md` and `<glossary>`, and returns only corrected `[n]` paragraphs, which the script substitutes.
- **Re-check.** The check runs again, and what remains becomes флаги.
- **Footnotes.** More than 10 footnotes in a глава is a флаг at once.

See spec: Checks (soft), user stories 14–19.

**Blocked by:** 03, 04, 06

**Status:** resolved

- [x] The term check can be switched off in config.
- [x] Флаги go to `flags.jsonl` (глава, check, `[n]`, excerpt) and stdout, never into the md.
- [x] A правка answer that returns paragraphs not asked for, or that fails to parse, is ignored, and the violations become флаги. The run continues.
- [x] The правка call is logged in `usage.jsonl` as its own step.

## Answer

- `checks.soft` (pymorphy3, any-parse lemma intersection, ё folded; a multi-word ru must match as a contiguous lemma sequence; the term only has to appear somewhere in the translated глава) returns `term_missing`, `term_obsolete` and `footnotes_many` findings.
- Config: `term_check` (default true) switches the term check off; with it on, `[steps.pravka]` and its role file are required (a missing file is a startup error). The role file is not created in the repo. The footnote flag is not switchable.
- `runner._soft_pass`: one правка per глава (`prompt.pravka`: remarks `[n]`, оригинал + translation of affected paragraphs ±1, style.md, glossary), logged as step `pravka` in `usage.jsonl`, behind the limit gate. The answer is applied only if it parses as `[n]` lines, asks for nothing extra and has no CJK; otherwise it is ignored, as is a failed call. After the re-check the remainder goes to `flags.jsonl` and stdout after the commit, never into the md.
- Tests: `tests/test_soft_checks.py`, `tests/test_pravka.py`.
- Single-character zh keys are deliberately skipped by the term check (`len(k) > 1`): a noise guard, consistent with `Termbase.find`/`load`, which reject or ignore them. An `устаревший` ru that only occurs inside a current term's ru span (old "Дао" in current "Великое Дао") is not a violation.

Final review fix: the term check finds keys by longest match (like `Termbase.find`), so 古月 inside 古月方源 raises no `term_missing`; a `term_missing` finding is emitted for each paragraph (up to 5) where the term occurs.

Contract fix (gu-prompts/01): remark and флаг details are `[n] zh — ru` for `term_missing` and `[n] старый → действующий` for `term_obsolete`. Before, `term_obsolete` showed a piece of the translation and the правка was not told the variant to use.
