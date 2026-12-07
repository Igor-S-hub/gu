# 08: Составитель затравки

**What to build:** the prompt for the agent that composes the затравка of the термбаза from the ranked candidates (`rank-candidates`). It runs outside the script, once, before the pilot; the pilot uses its result.

**Blocked by:** 02

**Status:** ready-for-agent

Requirements (sources: gu-translation/06, 08, 10; gu-pipeline/06, 12, 13; decisions in the Comments below):
- **Input:** the ranked list over the whole novel (all `…蛊` + the top 400 others) and read access to the оригинал; the role gets the tools it needs. It never sees `GLOSSARY.md`, so the prompt defines every project word it uses.
- **Per candidate:** look at it in 2–3 places of the text; drop garbage (fragments, common words); merge aliases; assign type from the fixed list, ru per `style.md`, a note only where the key is ambiguous or its sense matters for the phrase, the глава of first appearance.
- **Ядро:** not picked by this agent; the script computes it per volume (gu-pipeline/13).
- **style.md:** base vocabulary (蛊师, 仙蛊, 杀招…) stays in style.md and is skipped; specific terms used as style examples get entries with the same ru; the five regions move from style.md to the термбаза.
- **Only the оригинал** is a source; existing translations are not used.
- **Output:** the termbase file in the format of gu-pipeline/06 (first chapter as a global number).
- **Scale:** ~1500 candidates; an orchestrator Claude Code session dispatches one subagent per portion (~50), with progress kept in a file, so a fresh context can resume. The first portion is reviewed before the rest.
- **Completion criterion:** every candidate is accepted, merged as an alias, or rejected — none left undecided.

- [ ] The prompt exists, and a run on the whole-novel candidates produces a loadable termbase.
- [ ] Passes the shared requirements in the spec.

## Comments

### Agent: questions before writing the prompt (revised after a review subagent)

Read in full: the gu-translation map and tickets 01–10; the gu-pipeline spec, 06 and 12; the gu-prompts spec, 01, 02, 06 and 09; `termbase.py`, `candidates.py`, `checks.py`, `prompt.py`, `roles/translator.md`, `roles/arbiter.md`. Facts:

- `rank-candidates`: volume 1 = 497 candidates (97 `…蛊` + 400), `/tmp/cand-v1.txt`; whole novel = 1525 (1125 + 400), `/tmp/cand-all.txt`.
- Samples are the first three chapters in corpus order where the string occurs (also inside longer strings), given as `volume/local`; `first` is a global number, and no code reads it beyond the termbase file. An approximate first chapter is enough.
- The затравка is loaded, not merged, so nothing queues a shared ru inside it; one ru on two entries is legal (the арбитр's `keep` on an alias leaves exactly that).
- Every accepted entry is enforced: `term_missing` (`checks.py:151`) sends the глава to правка when the ru is absent in any form.
- The ядро sits in the cached stable prefix (`prompt.py:22`, spec story 7) and is the list the human vetoes.

**Ticket fix, not a question (decided).** gu-translation/10: the pilot runs on «затравка термбазы по всему роману», and the run continues from глава 21 on it; spec story 47 agrees. So: whole novel, ~1500 candidates, first chapter as a global number. The ticket's "~600" and "a run on the volume 1 candidates" are the research estimate; I'll use volume 1 (497) only as the first trial and then fix the ticket text. OK?

**Q1. Engine.** Script steps are Codex (gu-translation/05), the затравка runs outside the script. Codex spends the Plus quota the pilot needs; Claude Code spends the separate subscription and can grep the оригинал (plain `claude -p`; `--bare` needs an API key, gu-translation/04). An unattended `claude -p` loop needs Read/Grep/Edit allowed. *Recommendation:* Claude Code.

**Q2. Deviations from the shared spec.** This agent uses tools and many portions; in Claude Code inside the repo `CLAUDE.md` loads and `GLOSSARY.md` is readable. That breaks "short, no tools" and "GLOSSARY.md never reaches the model" (gu-prompts/spec.md). *Recommendation:* accept the deviation for this one prompt and record it in the ticket; the layout rule (data on top, task below) still holds for the launch message.

**Q3. `--top` for the non-`蛊` section.** Real names sit at ranks 370–398 of 400 on the whole novel: 古月博 295 mentions, 葛光 253, 三叉山 204, 韩立 190 (`/tmp/cand-all.txt`). The decided range (300–500, gu-translation/06) is likely short. *Recommendation:* I inspect ranks 400–800 and report the precision of that tail; you decide whether to exceed 500.

**Q4. What counts as a term.** Every entry forces one ru everywhere and costs a правка when the translator varies it. Section 2 top has generic words: 蛊虫 (5363), 战力 (1989). *Recommendation:* accept a candidate only when one fixed ru is right in every occurrence (names, places, gu, species of комбинация, named concepts); a word whose Russian rightly varies with context is rejected.

**Q5. Terms fixed by style.md.** gu-translation/08 already sends species of комбинация (战场杀招…) and the spelling of each бессмертный гу to the затравка. Open: 蛊师, 蛊仙, 仙蛊, 杀招, the regions, 天庭. style.md allows variants for some (蛊仙 → «бессмертный мастер гу», where clear «бессмертный»), which a fixed ru would flag; 转 and 凡 cannot be keys (one character). *Recommendation:* include only those with one invariant ru in style.md (仙蛊, 杀招, regions, 天庭, 蛊师), ru copied verbatim; leave 蛊仙 out.

**Q6. Aliases.** The aliases field has no ru of its own, so an alias is another zh spelling that reads with the same ru. 古月方源 is not an alias of 方源 (style gives «Гуюэ Фан Юань»; gu-prompts/06 test); nicknames (方老魔) are separate entries. Candidates are sorted by score, so a form may come before its main entry. *Recommendation:* alias = same referent and same ru; when the main form is undecided, the alias line waits in the progress file as `alias: zh (pending)` and is resolved when zh is decided.

**Q7. Portions, resume, verification.** Progress file `seed-decisions.txt`, one line per candidate (`accept` / `alias: zh` / `reject: reason`); portion ~50 candidates per invocation; after each portion the agent runs `Termbase.load` and checks by grep that every key and alias occurs in the оригинал. The ядро and the Russian list are a separate final invocation. Manual relaunch or a shell loop?

**Q8. Ядро criterion.** *Default:* the 10–20 accepted entries found in the most chapters. Over the whole novel this favours late terms (仙道杀招 first at 3/184) that pilot chapters 1–20 never meet, but they sit in every prompt anyway as the stable prefix. Alternative: weight volume 1–2. Your call.

**Q9. Veto flow.** Decisions only say you may veto (gu-translation/06). *Proposal:* `seed-core.md` in Russian, `zh — ru — кто/что это — в скольких главах`; you write the objection, the agent proposes a new ru and updates dependent entries (a veto on «Гуюэ» touches every 古月… entry); you approve.

**Q10. Palladius.** A pinyin→Palladius table is deterministic; the risk is the hanzi reading (polyphones), where the model errs too, and pilot evaluators see only volume 1 ch. 1–20 and three probes. *Recommendation:* a small check script (pypinyin + table) that flags names whose ru differs from the table; the agent resolves each flag. Adds a dependency to the `seed` group.

**Out of the prompt (decided):** the затравка does not prefill the карточка — gender and ты/вы are tied to a chapter and written by the летописец (GLOSSARY: Карточка; gu-translation/02).

### Agent: after the human's answers

- **Q1:** Claude Code. Decided.
- **Scope:** whole novel, as in the spec; no separate volume 1 trial. The first portion is reviewed before the rest runs. The ticket text ("~600", "a run on the volume 1 candidates") is to be fixed accordingly.
- **Q2 (shared spec):** not "only volume 1" — it is that the spec's "no tools" rule cannot hold here, because this ticket requires read access to the оригинал. Everything else in the spec applies.
- **Q4, Q6 withdrawn:** already settled. Term = a candidate of one of the fixed types; garbage (fragments, common words) is rejected (this ticket, gu-translation/06). Alias = another name of the same entry (`roles/translator.md`, gu-prompts/06). Ordering (an alias met before its main form) is an implementation detail of the prompt.
- **Q5 decided:** gu-translation/08 draws the line: base vocabulary (蛊师, 蛊仙, 仙蛊, 杀招, 仙道/凡道杀招, 底牌, 转, 凡) is style, a human decision the арбитр may not touch ("Арбитр стиль не трогает"); specific instances (species of комбинация, each бессмертный гу) are термбаза. So the затравка skips the base vocabulary. Rule examples in style.md that are specific terms (方源, 春秋蝉, 月光蛊, 青茅山, 古月家族, 天庭, 方老魔, 酒虫) get termbase entries with the same ru: the example illustrates the rule, the entry fixes the variant. The five regions are a mapping list, not an example: they move from style.md to the termbase (the rule keeps 天庭 as its example).
- **Q7 restated:** ~1500 candidates do not fit one context, so ~30 portions of ~50, each in a fresh context. Who starts each portion? (a) you, by hand, ~30 times; (b) a shell loop of `claude -p`, unattended, with Read/Grep/Edit allowed; (c) an orchestrator Claude Code session that dispatches one subagent per portion and checks the progress file between them. Recommendation: (c).
- **Q9 restated:** after the run you get the Russian list of the ядро. If a variant sounds wrong to you: you name it and why; the agent proposes a replacement; you approve; the agent also changes dependent entries (a veto on «Гуюэ» changes every 古月… entry). Agree?
- **Still open, my recommendation stands unless you object:** Q3 (inspect ranks 400–800 before fixing `--top`), Q8 (ядро = most chapters), Q10 (Palladius check script).

### Decided (human)

- Q2: the role gets the tools it needs (read the оригинал, run the check scripts). GLOSSARY.md never reaches it: like every role, the prompt defines each project word it uses.
- Q7: (c), an orchestrator Claude Code session dispatches one subagent per portion.
- Q9: agreed as restated.
- Q3, Q8, Q10: re-asked in plain words in the chat.
- Q3: `--top 400` stays.
- Q10: no Palladius script now; the pilot shows how often the model errs, then decide.
- Q8: the human proposes a ядро per volume. Agent's proposal, pending the human's answer: the script computes it, not the seed agent — at the first пачка of each volume, the 15 current entries found in the most chapters of that volume. A пачка never crosses a volume, so the prefix stays stable for the cache. The `core` flag in `termbase.txt` is dropped; the seed agent picks no ядро; the veto list per volume is generated by the script. Needs a new gu-pipeline ticket (changes the resolved gu-pipeline/06).
- Q8: agreed; ticket gu-pipeline/13. Requirements above updated to all decisions.

### Agent: implementation (in progress)

- `roles/seed.md` (portion worker) and `roles/seed-orchestrator.md` (orchestrator session).
- `python3 -m gu_pipeline seed-check` (`gu_pipeline/seed.py`, stdlib only): prints the next undecided candidates; checks decisions against `termbase.txt`, termbase format, shared ru, keys absent from the оригинал; fills the first chapter (global) of entries that lack it. `COMPLETE` is the completion criterion.
- `termbase.txt` pre-seeded with the style.md examples that are terms and the five regions, which left `style.md`.
- Open: the model of the orchestrator and of the subagents (asked in chat).
