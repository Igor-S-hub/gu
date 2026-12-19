# Termbase noise: `term_missing` fires on ordinary words and on substrings

Status: needs-triage
Type: bug

## Problem

The `term_missing` check (`gu_pipeline/checks.py`, `soft`) compares the original paragraph with the translation. When the original holds a termbase zh key and the chapter's translation has no occurrence of the entry's ru variant, the finding becomes a remark for the `pravka` step, which rewrites the paragraphs to insert the variant.

A sample of 27 flags left in `flags.jsonl` (one per entry, different chapters) found 0 confirmed defects, 24 false positives and 3 unclear. The sample is biased: the file keeps only the findings that remained after `pravka`, and drafts before `pravka` are not stored, so the true share of real defects is unknown. Two independent causes:

1. **Ordinary words are in the termbase.** An estimate from 90 entries is 10-15% borderline and about 10% ordinary words (not a full count). Examples: 相信 («полагаю», 186 flags), 力量 (568 flags), 暗道 («подумала»), 食道 («пищевод»), 本体, 恶念. The matcher cannot tell the term sense from the plain sense, and it does not read the entry's `note`, which often says so (e.g. 暗道, 年蛊, 力气).
2. **Zh keys are matched as plain substrings.** `_longest_match_entries` scans left to right with `startswith`, and Chinese has no spaces. Real terms match inside longer words: 人气 inside 人气势汹汹 («разъярённая толпа»), 界蛊 inside 世界蛊虫, 月蛊 inside 霜霖月蛊 (a different gu), 毒蛊 inside 月毒蛊, 道 in «方正道» («сказал Фан Чжэн») as 正道. Cleaning the entries does not remove this cause.

A smaller third cause is on the ru side: lemmatisation misses inflected names and hyphenated compounds («Гуюэ Мо Бэя», «в доме-дереве»), and paraphrased renderings («второго или третьего разряда») do not match.

## Effect

- `pravka` and `retropravka` take 23.7% of all tokens (10.1M of 42.8M, 1139 calls; 825 `pravka` calls against 421 translator calls). The share caused by `term_missing` is not measured.
- Forced rewrites can damage the text: 力气蛊 now reads «гу ци силы» in vol 2, chapters 116 and 122 (the entry's `note` says to translate by sense).
- The termbase size itself costs little: the prompt glossary is bounded (about 300-800 tokens per chapter) and `checks.soft` takes 0.3-0.4 s per chapter.

## Out of scope

The fix is not chosen yet. Candidates: word segmentation of the original, a matcher that reads `note`, pruning ordinary-word entries, dropping the check for short keys.
