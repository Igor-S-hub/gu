# 12: Ranking затравка candidates

**What to build:** a `rank-candidates` command that ranks term candidates over the whole оригинал. It uses frequencies, nested-term filtering by C-value, accessor variety and the jieba dictionary against general vocabulary, and outputs all `…蛊` candidates plus the top 300–500 others with counts and sample locations. It ports `research/term_candidates.py` from the `research/termbaza-praktiki` branch. Composing the затравка from this list is agent work outside the script.

See spec: Seed ranking, user story 47.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] Runs over all 6 volumes.
- [ ] On volume 1, the `…蛊` candidates match the research result (≈101, ≈80% precision).
- [x] The output is a plain file an agent can read section by section.

## Answer

Added `gu_pipeline/candidates.py` and the `rank-candidates` command (`python -m gu_pipeline rank-candidates [--out termbase-candidates.txt] [--top 400] [--volume N]`); jieba is the optional group `seed`. Nested filtering is the research script's 70% prefix/suffix coverage rule (a C-value-style suppression), not the full C-value formula. The output has two sections (all `…蛊`, then top-N others) with counts, entropies and sample locations volume/chapter. All 6 volumes: 1125 `…蛊` candidates, 52596 in total, 61 KB, about a minute or less.

Volume 1: 97 `…蛊` candidates against ≈101 in the research. The difference is the jieba general-vocabulary contrast, which the research did not use in its suffix-only run. The ≈80% precision is NOT measured: it needs a manual review of the list, so the second box stays unticked. The generated file is not committed.
