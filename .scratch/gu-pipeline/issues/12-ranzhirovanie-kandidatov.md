# 12: Ranking затравка candidates

**What to build:** a `rank-candidates` command that ranks term candidates over the whole оригинал. It uses frequencies, nested-term filtering by C-value, accessor variety and the jieba dictionary against general vocabulary, and outputs all `…蛊` candidates plus the top 300–500 others with counts and sample locations. It ports `research/term_candidates.py` from the `research/termbaza-praktiki` branch. Composing the затравка from this list is agent work outside the script.

See spec: Seed ranking, user story 47.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Runs over all 6 volumes.
- [ ] On volume 1, the `…蛊` candidates match the research result (≈101, ≈80% precision).
- [ ] The output is a plain file an agent can read section by section.
