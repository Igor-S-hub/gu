# How to proofread a long LLM translation with LLM agents

Ticket 13. Researched 2027-01-02.

Read depth: **[read]** = the relevant sections of the source were read (some through a fetch tool that summarises the page); **[abs]** = abstract or search snippet only; **[repo]** = taken from the earlier research here, not re-read; **(inference)** = my conclusion, not a source's claim.

Transfer warning: almost no evidence below is about zh-ru literary proofreading with Claude. Most of it comes from MT *evaluation* of short segments (en-ru, en-de, zh-en), English grammar correction, code review, or document auditing. No study found tests the pipeline planned here.

## 0. Already settled by the earlier research

From `research/recenzenty:research/recenzenty.md` and `research/gotovye-resheniya:research/gotovye-resheniya.md` [repo]. Both were written to design translation with a local 14B model, so cost arguments there do not carry over.

- One critique-and-edit round pays; further rounds add almost nothing ([TEaR](https://arxiv.org/html/2402.16379), [Chen et al.](https://arxiv.org/html/2306.03856v2)).
- A final "proofreading" stage added little on top of one revision ([Briakou et al.](https://arxiv.org/html/2409.06790): MetricX 2.24 -> 2.20, lower is better).
- Rewriting without the source degrades meaning ([Chen et al.](https://arxiv.org/html/2306.03856v2)).
- LLM post-editors can hallucinate edits ([Raunak et al.](https://arxiv.org/abs/2305.14878)); self-correction without an external signal is unreliable ([Huang et al.](https://arxiv.org/abs/2310.01798)).
- Mechanical checks (omissions, leftover Chinese characters, glossary terms) come before LLM review.
- Names and terms are kept consistent by a termbase; a term-checking pass after translation is cheap insurance.
- The DITING benchmark points at zero pronouns (who speaks or acts) as a weak spot in web novels ([DITING](https://arxiv.org/html/2510.09116v2)).

Left open, and covered below: source vs target-only, separate passes, false positives, over-editing, chunk size, several reviewers.

## 1. Target text alone vs comparison with the source

- **Human revision, French.** 14 professional translators revised with and without the source. With the source the result was better on all criteria; target-only revisers missed 890 needed corrections against 727, and introduced 89 errors while correcting 81 ([Brunette, Gagnon & Hine 2005, as reported in this review](https://www.jostrans.org/article/download/7312/6643?inline=1)) [read, secondary]. The review cautions that it is one study and the subjects may not have been used to target-only revision.
- A later Dutch-French study (Robert et al. 2014) found target-only revision not significantly worse in quality or error detection, but not faster either; Robert's thesis found procedures that use the source better than target-only ([TTR abstract](https://releve.erudit.org/fr/revues/ttr/2014-v27-n1-ttr02600/1037120ar/resume/)) [abs; the page itself returned 403]. The human evidence is therefore mixed.
- **Omissions and additions** can only be established against the source. [Gain et al. 2026](https://arxiv.org/pdf/2608.20925) (position paper) argue that source-free judging fails on omissions, additions, negation and named entities [abs].
- **Target-side models** fix errors visible in the target but do poorly on errors that are only visible from both sides (["Automatic Correction of Human Translations"](https://arxiv.org/pdf/2206.08593)) [abs; human translations, pre-2023 models].
- **LLMs may not use the source well.** In LLM-as-judge experiments, adding the source sometimes *hurt* accuracy (["Lost in the Source Language"](https://arxiv.org/abs/2401.06568)) [abs; older models, score prediction rather than proofreading]. So "give it the original" does not by itself guarantee that it checks against the original.
- **Literary text.** GPT-4o-mini GEMBA-MQM struggled to rank professional literary translation above literal LLM output (9.6% of cases, against 94.4% for professional human SQM) and concentrates on accuracy errors, being weak on fluency and style ([Zhang et al. 2024](https://arxiv.org/pdf/2410.18697v2.pdf)) [read in part; small old model].

Which errors each reading finds (inference from the above; no study gives a per-type table for LLMs):

| Error | Russian alone | Against the original |
|---|---|---|
| Jarring or calqued Russian, broken agreement | yes, and without source interference | yes, but attention is shared |
| Name or term varying between chapters | yes, if the reader sees enough chapters or the termbase | yes |
| Consistent but wrong name/term | no | yes |
| Fluent mistranslation, wrong speaker or subject, negation | only when it contradicts the context | yes |
| Omission, addition | rarely | yes |

Since errors of meaning are a target of this project, a target-only pass cannot replace the bilingual one. It is a complement.

## 2. Separate passes per error type vs one pass

Weak evidence, and it does not favour fine splitting.

- [Popov et al. 2026, "Beyond Prompts"](https://arxiv.org/pdf/2610.33741) (en-ru span detection, frontier models) [read in part]. Splitting into a semantic and a non-semantic pass and concatenating: recall 51.5 -> 54.8, precision 46.2 -> 37.6, F1 48.7 -> 44.6. Merging the two with an LLM: precision 51.1, recall 41.0, F1 45.5. Decomposition alone gave limited benefit.
- [M-MAD](https://arxiv.org/html/2412.20127v3) reports gains from per-dimension judging (segment-level correlation 0.517 vs 0.472 for GEMBA-MQM), but the pipeline also has debate and a final judge, so the effect of splitting is not isolated [abs/snippet].
- In code review, Anthropic's product runs several agents that look for issues in parallel, then one verification step ([docs](https://code.claude.com/docs/en/code-review)) [read; code, no measurements].

Inference: do not spend one Opus pass per MQM category. If passes are split, split by **what the reader needs in context** (Russian only vs Russian + original + termbase slice), because that changes what can be seen, and move anything mechanical to scripts.

Instruction quality matters more than pass count in Popov et al.: span F1 ranged from 27.0 (GEMBA-MQM prompt) to 39.3 for a detailed protocol with examples (GPT-5.2), and **noisy few-shot examples did worse than none** (37.0 vs 39.3). MQM- and ESA-style short prompts were high-precision, low-recall, including on major errors.

## 3. Detection vs fixing; false positives

### How noisy detection is

- Best single-call LLM evaluator in Popov et al. (en-ru): precision 46.2, recall 51.5. Human annotator against human reference on the same data: precision 44.3, recall 46.8. "Precision" here is agreement with one annotation set, so part of the "false positives" are real errors that the other annotator did not mark. Models differ a lot: some flag more than twice as many errors per segment as the human.
- GEMBA-MQM with 2024 open models (WMT22): only 9-21% of predicted spans matched human spans ([Lu et al., MQM-APE](https://arxiv.org/html/2409.14335v2)) [read; weak old models].
- On scientific papers, the best model in May 2025 (o3) had 21% recall and 6% precision on serious errors, and rarely found the same ones across runs ([SPOT](https://arxiv.org/abs/2505.11855)) [abs; different task, shows the floor on long documents].

### Ways to filter

1. **Verify by fixing** (MQM-APE): produce a fix for each flagged error and keep the error only if a pairwise check says the fixed text is better. It removed about 24-58% of flagged errors (computed from their table), mostly minor ones; span precision rose only slightly (for example 16.2 -> 17.2); cost about 2x ([source](https://arxiv.org/html/2409.14335v2)) [read]. Filtering reduces volume more than it raises precision.
2. **Separate find and verify stages.** Anthropic advises telling the finding agent to report everything with confidence and severity and to leave filtering to a later step, because "only report high-severity issues" makes the model silently drop real findings ([Opus 4.8 guide, "Code review harnesses"](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-4-8)) [read; code review, vendor claim, no numbers]. The same guide says that if you self-filter in one pass, state a concrete threshold.
3. **A second look.** In Popov et al. a reviewer that only adds missed spans raised recall 51.5 -> 58.4 but cut precision 46.2 -> 40.5; a reviewer allowed to also edit or drop spans ended at 52.2 / 46.3 (F1 49.1 vs 48.7), a very small gain.

Inference: keep detection and editing in different agents. The verifier should get the flagged passage with the original and context, try to refute the finding, and not see the finder's reasoning. Nobody measured this exact design.

## 4. Keeping the editor from rewriting

- LLMs over-edit by default: minimal-edit grammar correction with a plain instruction rewrites correct spans ([Karpo & Chernodub 2026](https://arxiv.org/pdf/2609.10810)) [read in part]. LLM proofreading of learner text reworks vocabulary and structure far more than human proofreaders ([Sung et al.](https://arxiv.org/pdf/2506.09021)) [abs; English L2, ChatGPT-4o and small open models].
- Prompt measures that helped there: a **closed list of what counts as an error**, plus minimal-edit few-shot examples ("do NOT rewrite or paraphrase"). Best scores for Claude Opus 4.6 and Gemini 3.1 Pro came from minimal-edit few-shot + taxonomy ([Karpo & Chernodub](https://arxiv.org/pdf/2609.10810)). English sentence-level GEC.
- Batching more sentences per request reduced edit rate and raised precision, but lowered recall and fluency; best F0.5 at about 15 sentences for the large models (same source). So **input size trades recall for restraint**.
- Self-refinement raises fluency while amplifying the model's preference for its own output ([Xu et al., ACL 2024](https://arxiv.org/abs/2402.11436)) [abs]. Accurate external feedback reduces this.
- Anthropic's suggested wording for Sonnet 5.6 unrequested changes: "Make the smallest change that fully does what the user asked. [...] If you think another change [...] would help, suggest it instead of doing it." The guide notes the model then sometimes skips small fixes the user did want ([guide](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6)) [read; office tasks, not editing prose].

Inference, the controls that follow:
- The editor receives only approved findings, each as a quoted span with a replacement or a defect to fix, and returns `old -> new` pairs, not a rewritten chapter. A script applies them and rejects any change outside the quoted span. This makes over-editing structurally impossible instead of asking for restraint.
- A finding must name its error class from a closed list and, for meaning errors, quote the Chinese. "Sounds better" has no class and cannot be filed.
- Never let the editor "polish" a chapter.

## 5. Chunk size and several reviewers

### Size

- Detection falls as input grows. FIND (inconsistencies planted in long documents, median 35k tokens): best model found 64%; the score drops by about 2.6 points per 10k input tokens, which the authors call correlative, not causal ([FIND](https://arxiv.org/pdf/2512.18601v1)) [read in part].
- SPOT: giving the model only the page with the error instead of the whole paper raised recall by 13.5 points (Gemini 2.5 Pro), 8.5 (o3), about 2 (Claude 3.7 Sonnet) ([SPOT, appendix B.1](https://arxiv.org/pdf/2505.11855)) [read in part; 36 instances].
- Anthropic: for 20k+ tokens put the documents first and the instructions and query at the end ([best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)) [read].
- **No study sweeps chapters per call for literary proofreading.**

Repo arithmetic: volume 2 is 2.22M characters in 206 chapters, about 10.8k characters, roughly 4k tokens per Russian chapter (token ratio is an estimate). With the original and termbase slice that is about 7-8k per chapter, so the 100k cap allows at most 7-8 chapters bilingually. Inference: start at 3-5 chapters per agent (consecutive, so cross-chapter slips are visible) and let the pilot compare with 1 and 8.

### Several reviewers

- Diversity of *models* helps: fusing Claude Opus 4.6, GPT-5.4 and Gemini 3.1 Pro with an LLM gave recall 60.3, precision 45.8, F1 52.1 vs 51.5 / 46.2 / 48.7 for one. Sampling the same model again or varying the strategy gave consistently smaller gains ([Popov et al.](https://arxiv.org/pdf/2610.33741)) [read]. The fuser matters; Claude was the best fuser there.
- Plain union of reviewers raises recall and costs precision; a merge step that discards wrong points is needed ([Popov et al.](https://arxiv.org/pdf/2610.33741); [SWR-Bench](https://arxiv.org/html/2509.01494v1), code review, F1 up to +43.67% with multi-review aggregation [abs]).
- Inference: with Claude-only reviewers, two identical Opus readers are poor value. Two readers with *different inputs* (Russian only; bilingual) give more diversity per token. Majority voting would discard exactly the findings only one of them can see, so merge by union and then verify.

## 6. Implications for the design (all inference)

1. Scripts first: omissions by paragraph alignment, leftover CJK, termbase forms.
2. Bilingual reviewer (Opus) over every chapter, coverage-style prompt, closed error classes, confidence and severity.
3. A Russian-only reader as a separate, optional pass; keep it only if the pilot shows it finds things the bilingual one misses.
4. Dedupe, then verify findings in fresh context; the user approves classes, not lines.
5. Sonnet applies span-level replacements; a script enforces the boundary.
6. One round. No loop until zero findings: a further pass will always report something.
7. Expect to miss a lot. Recall near 50% in the best evaluation setups means the result cannot be described as "all errors removed".

### What the pilot (ticket 15) should measure

Because the user reads no Chinese and no outside evidence matches this case, plant known errors (wrong speaker, dropped sentence, swapped name, dropped negation, calque) into a few already-checked chapters and measure:
- recall of the bilingual reader, the Russian-only reader, and both together;
- the same at 1, 4 and 8 chapters per agent;
- share of findings the verifier rejects, and a hand sample of rejected and accepted ones;
- tokens per chapter.

Planted errors are easier than natural ones, so treat recall as an upper bound; add the user's real remarks (for example the volume 2 slip) as natural test cases.

## 7. Where the evidence is weak

- Source vs target-only for LLM proofreading: no direct study found; human studies are small and disagree.
- Separate passes per error type: one relevant ablation (two-way split, evaluation task, en-ru).
- Chunk size: extrapolated from document auditing and English grammar correction.
- Over-editing controls: English sentence-level data and vendor advice; span-locked replacement is an engineering argument, not a measured result.
- Verification stage: measured gains are small (MQM-APE, self-review); the case for it here is mainly that it cuts what the user must look at.
