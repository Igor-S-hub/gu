# 02: Перевод пачки end to end

**What to build:** `run` translates the novel from the first untranslated глава, one пачка at a time.
- The script indexes the оригинал (volume, local and global number, title, paragraphs, hanzi count).
- It forms пачки of consecutive глав of one volume within `batch_hanzi`, with at least one глава per пачка.
- The переводчик prompt holds `style.md` first, then the глав in mirror form.
- The script calls the переводчик through the Движок, parses the mirror answer and runs the hard checks.
- It writes each глава as md with a `## Глава N. <title>` title and without `[n]`, then commits the пачка.

See spec: Corpus, Batcher, Mirror, Prompt builder, Checks (hard), Run loop.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] The pipeline config file in the repo holds model and effort per step, `batch_hanzi` and the role file and `style.md` paths. A missing role file or `style.md` stops the run at startup.
- [ ] Пачки never cross a volume, respect `batch_hanzi`, and always contain at least one глава.
- [ ] The mirror input numbers глав (`<chapter id="NNNN">`) and paragraphs (`[n]`). The parser accepts exactly the same skeleton back (`<title>`, `[n]` paragraphs, `<notes>`, `<new_terms>`, `<term_objections>`) and never guesses.
- [ ] Hard checks: the answer parses, all глав are present, each `[n]` occurs exactly once and is non-empty, and no paragraph contains CJK characters (footnotes are exempt). Any hard failure stops the run and leaves nothing committed for that пачка.
- [ ] Each accepted глава is written under `translation/ru/volume N/<n>.md` with the title set by the script and `[n]` removed. One commit per пачка.
- [ ] Stdout shows пачка and глава lines without indent and steps indented by 4 spaces, with time, tokens and `session_id`.
- [ ] A real run translates the first пачка of volume 1.
