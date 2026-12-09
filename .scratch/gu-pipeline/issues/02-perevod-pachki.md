# 02: Перевод пачки end to end

**What to build:** `run` translates the novel from the first untranslated глава, one пачка at a time.
- The script indexes the оригинал (volume, local and global number, title, paragraphs, hanzi count).
- It forms пачки of consecutive глав of one volume within `batch_hanzi`, with at least one глава per пачка.
- The переводчик prompt holds `style.md` first, then the глав in mirror form.
- The script calls the переводчик through the Движок, parses the mirror answer and runs the hard checks.
- It writes each глава as md with a `## Глава N. <title>` title and without `[n]`, then commits the пачка.

See spec: Corpus, Batcher, Mirror, Prompt builder, Checks (hard), Run loop.

**Blocked by:** 01

**Status:** ready-for-human

- [x] The pipeline config file in the repo holds model and effort per step, `batch_hanzi` and the role file and `style.md` paths. A missing role file or `style.md` stops the run at startup.
- [x] Пачки never cross a volume, respect `batch_hanzi`, and always contain at least one глава.
- [x] The mirror input numbers глав (`<chapter id="NNNN">`) and paragraphs (`[n]`). The parser accepts exactly the same skeleton back (`<title>`, `[n]` paragraphs, `<notes>`, `<new_terms>`, `<term_objections>`) and never guesses.
- [x] Hard checks: the answer parses, all глав are present, each `[n]` occurs exactly once and is non-empty, and no paragraph contains CJK characters (footnotes are exempt). Any hard failure stops the run and leaves nothing committed for that пачка.
- [x] Each accepted глава is written under `translation/ru/volume N/<n>.md` with the title set by the script and `[n]` removed. One commit per пачка.
- [x] Stdout shows пачка and глава lines without indent and steps indented by 4 spaces, with time, tokens and `session_id`.
- [ ] Smoke run with stub role/style, not the repo config, translated the first пачка of volume 1 (done; the box stays open until a run with the real role file and `style.md`).

## Answer

Code in `gu_pipeline/`: `config.py` (TOML loader), `corpus.py`, `batcher.py`, `mirror.py`, `prompt.py`, `checks.py` (hard), `mechanics.py`, `runner.py` (run loop), `ledger.py`, `__main__.py`. Config is `pipeline.toml` in the repo root (`python -m gu_pipeline run [--config] [--limit-chapters N] [--dry-run]`). Tests: `tests/test_mirror_checks.py`, `test_corpus_batcher.py`, `test_mechanics_config.py`, `test_run_loop.py` (fake Engine call in a throwaway git repo). The spec limits tests to the Codex contract; these extra cheap tests cover pure code where a hard check must not give a false positive.
- `roles/translator.md` and `style.md` do not exist in the repo (out of scope), so `run` stops at startup with a config error until they are written. `pipeline.toml` declares only the `translator` step; later tickets add steps.
- Mirror: ids are 4-digit global numbers, the title is the zh title without `第N节：`. The parser is strict (no code fences, no chatter, one line per paragraph, one line per footnote); `<new_terms>` and `<term_objections>` are parsed but not used yet (termbase tickets).
- `## Глава N.` uses the local number in the volume (the file name). Hanzi count is title plus paragraphs.
- Any engine failure (including network/usage limit) is a hard stop for now; retry and waiting belong to tickets 04/05. A stop prints the reason and `session_id` and appends to `failures.jsonl`. `usage.jsonl` and `failures.jsonl` are written to the repo root and not committed.
- `--limit-chapters N` stops after at least N глав (whole пачки). `--dry-run` prints the invocations.
- Smoke run: a throwaway repo outside this one, config and a minimal role/style in `/tmp`, model `gpt-6.2-sol`, effort low, `batch_hanzi=3000`. The first пачка of volume 1 is глава 1 alone (2624 hanzi; глава 2 would exceed 3000). It took 77 s, 8723 input tokens, 3551 output; hard checks passed and one commit was made there. Nothing from that run is in this repo. The quality of the translation was not reviewed.
- Review fixes: files are drafted in a temp dir and moved into place right before the commit; a failed commit deletes them and unstages them; `run` refuses to start when `translation/ru` has uncommitted files. The CJK check now also covers CJK punctuation (U+3000-303F) and fullwidth forms (U+FF00-FFEF), in paragraphs and in `<title>` (footnotes exempt).

Final review fixes: `--dry-run` prints the translator invocation and then the argv of every later step (chronicler, plot_shrink, pravka, periodic steps) with a placeholder message, because those messages depend on model answers; conditional steps are marked. `run` discards uncommitted `translation/ru` drafts instead of refusing, but refuses on dirty термбаза/queue/карточка files: see ticket 04.

Contract fixes (gu-prompts/01): `mirror.parse` returns structured `new_terms` (zh, ru, type, note), `aliases` (alias, zh) and `term_objections` (zh, ru, rationale). A malformed line in `<notes>` (bad form or repeated `k`), `<new_terms>` or `<term_objections>`, and a `[^k]` mark in `<title>`, no longer stop the run or pass silently: the line is dropped and becomes a флаг (`bad_note`, `bad_term_line`, `bad_objection_line`). The skeleton rules are unchanged. Docstrings removed across the package; decisions kept as comments.
