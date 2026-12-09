Status: ready-for-agent

# Spec: translation pipeline script

Implements the pipeline charted in [the gu-translation map](../gu-translation/map.md); the decisions live in tickets [05](../gu-translation/issues/05-koncepciya-konveyera.md)–[10](../gu-translation/issues/10-pilot.md). Domain terms are those of `GLOSSARY.md` and stay in Russian: **глава**, **пачка**, **термбаза**, **затравка**, **карточка**, **летописец**, **правка**, **флаг**, **возражение**, **арбитр**, **ретроправка**, **примечание переводчика**, **рецензент примечаний**, **пилот**, **движок**.

## Problem Statement

The human wants to read «蛊真人» (6 volumes, 2334 глав) in Russian. No usable translation exists, and the human does not read Chinese. Every design decision for an AI-agent translation pipeline has been made, but nothing runs yet. Translating chapter by chapter by hand-driving a model is out of the question at this scale: the work must run unattended for weeks within the Codex Plus usage limit. It must survive interruptions, keep terminology and the character state consistent across thousands of chapters, and leave a record that lets the human judge quality and cost, first on the пилот and then on the whole novel.

## Solution

A small Python script drives the whole novel strictly in order, one пачка at a time. It calls Codex (`codex exec`) only for steps that need understanding of the text: переводчик, правка, летописец, сжатие сюжета, арбитр, ретроправка, рецензент примечаний. Everything that can be done exactly is done in code: batching, prompt assembly, finding terms and characters, parsing the "mirror" answer, checks, cleanup, merging the термбаза, git commits, waiting out the usage limit and accounting.

The human starts one command and can stop or kill it at any time. The next start resumes from the first uncommitted пачка. Each accepted пачка becomes one commit containing its глав, the термбаза and the карточка. Pilot variants are git branches that differ only in the pipeline config. Role texts and `style.md` are inputs the script reads from files; writing them is out of scope.

## User Stories

1. As the human, I want one command that translates the novel from the first untranslated глава onward, so that I don't have to drive the process.
2. As the human, I want глав processed strictly in order across the whole novel, so that the карточка always describes the story up to the current глава.
3. As the human, I want a пачка to be consecutive глав of one volume whose total Chinese characters fit `batch_hanzi`, so that I can tune the cost/quality trade-off with a single number.
4. As the human, I want a пачка to contain at least one глава even if it exceeds the budget, so that the longest глава (5904 hanzi) never blocks the run.
5. As the human, I want the pipeline config (model and effort per step, `batch_hanzi`, limit threshold, plot size limit, arbiter period) in a file in the repo, so that each pilot variant is just a branch with a different config.
6. As the human, I want effort above medium to be rejected by the config loader, so that the "change the model, not the effort" decision is enforced.
7. As the human, I want the stable part of the prompt (`style.md`, the ядро of the volume) placed first and the per-пачка data after it, so that the cache prefix is reused between calls.
8. As the human, I want the переводчик prompt to contain the plot part of the карточка, the character rows for characters found in the пачка, the `<glossary>` with terms found in the пачка, the tail of the previous глава (2 last paragraphs of original and translation) and the глав in mirror form, so that the model gets exactly the context decided in tickets 02/05/09.
9. As the human, I want terms and character names found by longest-match over zh keys and aliases, without single-character keys, so that short keys don't produce false hits.
10. As the human, I want `<glossary>` lines rendered as `zh — ru`, with a note only where the термбаза entry has one, so that the prompt stays short.
11. As the human, I want the mirror format to be the single contract with the model (the script numbers the глав and paragraphs, the model returns the same skeleton), so that the parsing is exact.
12. As the human, I want a "hard" failure (unparseable answer, missing глава, any `[n]` missing, duplicated or empty, Chinese characters in a paragraph) to stop the run immediately, discard the uncommitted пачка and record the check and `session_id`, so that I can fix the script or a prompt before more глав go bad.
13. As the human, I want a hard check never to produce a false positive, so that a stop always means a real problem.
14. As the human, I want a глава where a термбаза key occurs but its fixed ru variant (in any word form) does not, or where an `устаревший` variant appears, to get one правка call, so that terms stay consistent.
15. As the human, I want the правка to receive only the affected paragraphs ±1 neighbour (original and translation), the remarks, `style.md` and `<glossary>`, and to return only corrected `[n]` paragraphs, so that it cannot damage the rest of the глава.
16. As the human, I want violations still present after the правка to become флаги instead of stopping the run, so that soft problems don't block progress.
17. As the human, I want a глава with more than 10 footnotes to be flagged immediately, so that I can spot over-annotation.
18. As the human, I want the term check to be switchable off in config, so that I can disable it if the pilot shows it is noisy.
19. As the human, I want флаги written to `flags.jsonl` (глава, check, `[n]`, excerpt) and printed to stdout, and never into the translated md, so that the reading copy stays clean.
20. As the human, I want ё replaced by е, `[n]` removed, the title rendered as `## Глава N. <title>` with N set by the script, and footnotes renumbered with orphan marks or definitions removed, so that the output follows the style rules without spending model effort.
21. As the human, I want each translated глава saved under `translation/ru/volume N/<n>.md`, mirroring `original/`, so that I can find any глава by its original path.
22. As the human, I want `<new_terms>` entries dropped when their zh does not occur in that глава's original, when they are single-character, or when their type is outside the fixed list, so that garbage does not enter the термбаза.
23. As the human, I want new terms merged only after the пачка is accepted, the first variant fixed, and a new zh whose ru is already taken queued for the арбитр, so that rejected глав leave no trace.
24. As the human, I want `<term_objections>` queued for the арбитр without delaying the глава, so that the переводчик can disagree without breaking consistency.
25. As the human, I want the летописец called once per пачка with the original and translation, the current plot and the relevant character rows, returning the full new plot plus character-row additions and changes, so that the карточка stays current.
26. As the human, I want an over-limit plot to trigger one "shorten to N" call and then a флаг if still too long, so that the карточка cannot grow without bound but the run continues.
27. As the human, I want an unparseable or empty летописец answer retried once and then the run stopped, so that a broken карточка never propagates.
28. As the human, I want each accepted пачка committed in one commit with its глав, the термбаза and the карточка, so that the repo state is always consistent and resumable.
29. As the human, I want the арбитр run at the first пачка boundary where the global глава number (1–2334) reaches the next multiple of the arbiter period (50), so that term disputes are settled regularly.
30. As the human, I want every арбитр run to leave `arbiter/NNNN.md` even when the queue is empty, so that the file's presence proves the run happened.
31. As the human, I want a missed арбитр run to be caught up first on resume, so that an interruption never skips arbitration.
32. As the human, I want the арбитр to get excerpts that the script pulls from original and translation for each queued item, and to return decisions plus a Russian log, so that I can veto Russian wording afterwards.
33. As the human, I want a variant change to trigger ретроправка: the script finds affected глав by zh in the original, the model fixes only the sentences with the term, the old variant becomes `устаревший`, and the term check confirms it is gone, so that earlier глав follow the new decision without a full re-translation.
34. As the human, I want the рецензент примечаний run on the same period, receiving new footnotes with their zh phrase and translation, and its verdicts (keep / delete / replace the note text, the last two optionally with a phrase replacement on exact match only, otherwise a флаг) applied by the script, so that footnotes stay useful.
35. As the human, I want the рецензент примечаний switchable off in config, so that the pilot can decide whether it is needed.
36. As the human, I want the script to read both usage-limit windows (5 hours, week) via `codex app-server` before each пачка and wait until `resetsAt` + 2 min when either is at or above the threshold, so that the run never burns into the limit.
37. As the human, I want a "usage limit" error during a call to discard the result, wait and redo the пачка, so that a limit hit mid-пачка costs nothing but time.
38. As the human, I want the script never to spend a limit-reset credit, so that my subscription is not consumed beyond the plan.
39. As the human, I want network errors and 5xx retried without a cap, with a `HH:MM total_wait_time` line every 5 minutes, so that the run outlives outages and I can see it is waiting.
40. As the human, I want a killed or crashed run to throw away drafts of the uncommitted пачка and redo it from scratch on the next start, so that resuming is simple and never mixes sessions.
41. As the human, I want each пачка to start a fresh Codex session, with sessions kept (not ephemeral), so that I can inspect any call by `session_id`.
42. As the human, I want every model call appended to `usage.jsonl` (пачка, step, model, effort, input/cached/output/reasoning tokens, duration, exit code, `session_id`) together with the limit windows' `usedPercent`, so that the pilot can extrapolate cost per глава.
43. As the human, I want stdout to show пачка and глава lines without indent and each step indented by 4 spaces with time, tokens, flags and `session_id`, so that I can follow progress at a glance.
44. As the human, I want each Codex call stripped down (read-only sandbox, tools and features disabled, no environment context, no project docs, no memories, no web search, role via `model_instructions_file`), so that overhead stays ≈4.4K input tokens and the model only translates.
45. As the human, I want the pilot's chapter selection (core: volume 1 глав 1–20; probes such as 4/18 and 5/298 with an empty карточка) runnable through the same script, so that the pilot measures the real pipeline.
46. As the human, I want a chapter range and a "probe" mode (single глава, empty карточка, nothing merged back) as command options, so that probes don't pollute the main state.
47. As the human, I want a script that ranks term candidates over the whole novel (frequency, nested-term filtering by C-value, accessor variety, jieba dictionary vs. general vocabulary; all `…蛊` plus the top 300–500 others), so that the agent composing the затравка has a candidate list.
48. As the human, I want the termbase file to be plain and diffable, so that I can read and veto entries in git.
49. As a developer, I want a test that renders every step's Codex invocation through `codex debug prompt-input`, so that I can verify the model-visible input for free, without spending tokens.

## Implementation Decisions

**Deviations from the tickets.** Where tickets conflict, the later and more specific one wins:
- Title format is `## Глава N. <title>` (08/09), not `## Глава N: …` (05).
- A hard failure stops the run at once, without a retry (09), not "twice in a row" (07).

**Modules** (one small package; each is a plain module with a narrow interface):

- **Config.** Loads the repo config file. Per step: model and effort, with effort ≤ medium enforced. Also: `batch_hanzi`; limit threshold (default 80%); plot token limit (start ≈1.5K); arbiter/note-reviewer period (default 50); toggles for the term check and the рецензент примечаний; paths to role files and `style.md`. A missing role file or `style.md` is a startup error.
- **Corpus.** Indexes `original/volume N/<n>.md`: volume, local number, global number 1–2334, title line, paragraphs, hanzi count.
- **Progress.** Derives the next глава from the committed translation files. Holds no separate state file: git and files are the state. Detects a missed арбитр run (missing `arbiter/NNNN.md` for a passed boundary).
- **Batcher.** Greedy pass over consecutive глав of one volume within `batch_hanzi`, with at least one глава per пачка.
- **Mirror.** Renders the input and parses the output. The two directions are one module because they form one contract.
  - Block tags only at boundaries: `<chapter id="NNNN">`, `<title>`, `<notes>`, `<new_terms>`, `<term_objections>`.
  - Inside the blocks, plain text: `[n] …` paragraphs, `[^k]: …` footnotes, term lines `zh — ru — type[ — note]`, alias lines `X — алиас: zh`, objection lines `zh — proposed ru — rationale`.
  - Terms, aliases and objections live inside their глава. Parsing never guesses: a broken skeleton (глава blocks, `<title>`, `[n]` lines, tags) is a parse failure, and a parse failure is a hard failure. A malformed line inside `<notes>`, `<new_terms>` or `<term_objections>` is dropped and becomes a флаг, so the run goes on and the problem stays visible.
  - The exact input and output of each step, with examples, live in the role tickets (gu-prompts 03–07); the code is the source of truth.
- **Prompt builder.** Per step, assembles the user message with the stable part first. Role instructions are not part of the message; they go to `model_instructions_file`.
- **Checks.**
  - Hard: parse, all глав present, each `[n]` exactly once and non-empty, no CJK in paragraphs (footnotes exempt).
  - Soft:
    - term not matched: lemma comparison via pymorphy3; `устаревший` variants count as violations;
    - more than 10 footnotes.
  - Checks return findings and never call the model.
- **Mechanics.** ё→е, title, `[n]` removal, footnote cleanup and renumbering, `<new_terms>` filtering, file layout.
- **Termbase.**
  - Store: entry fields are zh, ru, type, note, first-chapter, aliases, status (`действующий`/`устаревший`). Types are fixed: персонаж, организация, место, гу, приём, ступень/понятие, существо, титул/прозвище, прочее.
  - Ядро (gu-pipeline/13): computed per volume by the script, not flagged in the file: the `core_size` current entries (`pipeline.toml`, default 15) whose zh or an alias occurs in the most глав of the volume, ties to the higher total count. Fixed at the first пачка of the volume in `core.txt` (`volume | zh`, committed with that пачка) and used by every пачка of the volume, so `style.md` + ядро is a byte-identical cache prefix. `gu_pipeline core <volume>` prints it in Russian for the human's veto (a hand edit of the термбаза before the volume starts; after that a variant change through the арбитр).
  - Lookup: longest-match, no single-character keys.
  - Merge: only on acceptance.
  - Arbiter queue: objections, ru collisions, suspected aliases.
  - On-disk format: a line-oriented text file kept in git. The exact format is the implementer's choice, as long as it is diffable and human-editable.
- **Card.** Two files: the plot text and the character table (zh name, aliases, ru, gender with the chapter where it was established, ты/вы forms of address). Selects character rows by names found in the пачка, applies летописец changes, enforces the plot size limit.
- **Engine (Codex adapter)** — the only module that touches Codex:
  - Builds the invocation for a step from config + role file + message.
  - Runs `codex exec` with the message on stdin and `--json` to get `session_id` and token usage.
  - Reads limit windows through `codex app-server` (`account/rateLimits/read`).
  - Classifies failures: network/5xx → retry; usage limit → wait and redo the пачка; other non-zero exit → hard stop.
  - The builder is split from the runner so that tests can render the same invocation via `codex debug prompt-input`.
- **Invocation contract** (from ticket 07):
  - Fixed flags: model via `-m`, effort via `-c model_reasoning_effort=…`, `-c model_instructions_file=<role>`, `-s read-only`.
  - Disabled features: `--disable` for `shell_tool`, `unified_exec`, `apply_patch_freeform`, `browser_use`, `browser_use_external`, `computer_use`, `goals`, `plugins`, `skill_search`, `sleep_tool`, `tool_suggest`, `hooks`, `code_mode_host`, `multi_agent`, `multi_agent_v2`, `apps` (real names in 0.174.0; `codex features list`). Known gap: `exec`, `wait`, `request_user_input*` and `collaboration.*` tools stay exposed.
  - Config validation: `codex exec --strict-config` is always passed (typos in override keys fail the call). `--ignore-user-config` is not used: it drops the global config and breaks the stripped-down setup.
  - Instruction switches: `include_apps_instructions`, `include_collaboration_mode_instructions`, `include_permissions_instructions` = false, `include_environment_context=false`, `project_doc_max_bytes=0`.
  - Other switches: `memories.use_memories=false`, `web_search="disabled"`.
  - Not used: `--ephemeral`, and `codex exec resume`, which is only a possible later pilot experiment.
  - Shared disables stay in the project `.codex/config.toml`; everything pipeline-specific is passed explicitly per call.
- **Periodic steps.**
  - At the period boundary, run the арбитр, then any ретроправки, then the рецензент примечаний if enabled.
  - Each returns results only; the script applies them, re-runs the checks on touched глав and commits.
- **Run loop.** For each пачка:
  1. limit gate;
  2. переводчик;
  3. hard checks;
  4. mechanics;
  5. soft checks;
  6. правка (one per глава with soft violations);
  7. soft re-check;
  8. флаги;
  9. летописец;
  10. plot limit;
  11. merge;
  12. write files;
  13. commit.

  Then the periodic steps when a boundary was crossed. Steps run strictly in sequence in one process.
- **Ledger.** Appends to `usage.jsonl` and `flags.jsonl` and prints the stdout progress lines.
- **Seed ranking.** A separate command that ranks term candidates over the whole novel (porting `research/term_candidates.py` from branch `research/termbaza-praktiki`). The затравка itself is composed by an agent outside this script; the script only needs to load the resulting termbase file.
- **Commands.**
  - `run`: optional chapter range or stop-after-N-глав.
  - `probe <volume>/<n>`: empty карточка, writes to a separate output location, merges and commits nothing to the main state.
  - `rank-candidates`.
  - `--dry-run` on `run`: prints the invocations instead of executing them.
- **Pilot variants.** No pilot mode: each variant is a branch with its own config. The script has no knowledge of variants.

## Testing Decisions

- Keep testing minimal, matching the script's simplicity. The one thing worth testing is that Codex is invoked correctly. The rest is verified by reading the pilot output.
- **Seam:** the Engine's invocation builder. For each step (переводчик, правка, летописец, сжатие сюжета, арбитр, ретроправка, рецензент примечаний), a test builds the invocation from a fixture config, a fixture role file and a short message. The test renders it via `codex debug prompt-input`, passing the same `-c`/`--disable` overrides and the message as the prompt argument. This is free: no model call, no tokens.
- **Assertions on the rendered input** (external behaviour only):
  - the role file text is present as instructions;
  - no tools are exposed (no `exec`/shell/apply_patch functions; without the disables the rendered list contains an `exec` tool);
  - no environment context, no CLAUDE.md/AGENTS.md content, no memories;
  - the user message is present verbatim, with the stable part first.
- **Assertions on the argv** for flags that `prompt-input` does not take: `-s read-only`, `-m <model>`, `--json`, no `--ephemeral`, message delivered on stdin.
- Tests require a local `codex` binary and are skipped when it is absent.
- No prior art: the repo has no tests yet. Use pytest.

## Out of Scope

- Role texts (`model_instructions_file` contents) and `style.md`: the script only reads them as files. Each gets its own ticket.
- Composing the затравка (agent work: filtering candidates, choosing ru) and the human veto on Russian wording.
- Running the пилот and the decisions taken from it (engine, effort, `batch_hanzi`, reviewers, term check on/off).
- A "род и обращения" LLM-reviewer: added only if the пилот shows the need.
- Sonnet and DeepSeek fallback engines: the Engine module is Codex-only; a fallback would be a new adapter if the пилот rejects Codex.
- Quality drift detection across 2334 глав, epub/fb2 packaging, and the use of existing translations.
- Parallelism and automatic "spend the remaining quota" mode.
- Tests beyond the Codex invocation contract.

## Further Notes

- `codex exec` (CLI 0.174.0) also offers `--strict-config` (fails on unknown config keys, which catches typos in the override list) and `--ignore-user-config` (removes the global config from the picture instead of overriding each key). Both are worth checking during implementation; adopt them if they don't break authentication or the project config.
- `codex exec --json` is the source of `session_id` and token counts; the observed event shape is recorded in a comment in `engine.py`.
- Without the disables, the `prompt-input` output for this repo includes an `exec` JavaScript tool; that makes it a good positive control for the "no tools" assertion.
