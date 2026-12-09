# 14: False matches of termbase keys inside other words

**What to build:** the matcher stops finding a termbase key where the string is not the term. Chinese has no word boundaries, and the left-to-right longest match (`Termbase.find`, `_longest_match_entries` in `checks.py`) takes any substring. Known cases from the seed:

- 道 as the verb "said / thought" before a colon: 暗道： ("thought to himself", ~98 of 236 hits of 暗道 «путь тьмы»), 有人道：, 语气道：, 传音道：, 声音道：, 方正道：, 白凝冰道：.
- A key inside a longer ordinary word: 年蛊 in 青年蛊师 / 中年蛊师 / 老年蛊仙 (~260 of 556 hits), 火蛊 in 鬼火蛊 / 走火蛊, 信蛊 in 相信蛊 / 言而无信蛊, 风道 in 仙风道骨, 信道 in 来信道.

Each false match puts a wrong entry into the translator's glossary and can make the term check demand the ru where the original has none. The same matches set a wrong `first chapter` in `seed-check` (年蛊 got chapter 12 from 青年蛊师; the gu first appears at 5/108).

Possible directions, for the implementer to weigh: skip an X道 key followed by `：` or `:` when the preceding text is a speaker; a stop list of longer words that shadow a key (青年蛊师 etc.), matched first and discarded; or both.

**Why:** the human's decision during the seed review (2026-12-07): file it, and fix it if the problems show up in translation. Today the seed covers the worst cases with notes on the entries, which travel into every prompt.

**Blocked by:** None

**Status:** needs-triage

- [ ] 他暗道：「…」 yields no 暗道 entry; 暗道 as a path still matches.
- [ ] 青年蛊师 yields no 年蛊 entry; 年蛊 alone still matches.
- [ ] `seed-check` first chapters use the same matcher.
- [ ] Notes on entries that only warn about false matches are removed once the fix lands.
