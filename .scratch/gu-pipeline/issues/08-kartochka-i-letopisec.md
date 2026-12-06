# 08: Карточка and летописец

**What to build:** the two-part карточка.
- **Plot.** A few lines, rewritten whole by the летописец on every пачка.
- **Character table.** zh name, aliases, ru, gender with the глава it was established in, ты/вы forms of address. The table file has no size limit.
- **Prompt.** The переводчик prompt gets the plot plus the rows of characters found in the пачка.
- **Летописец.** It runs once per пачка after the правка. It gets the оригинал and translation of the пачка, the plot and the found rows, and returns the full new plot plus row additions and changes.
- **Plot limit.** An over-limit plot gets one "shorten to N" call, then a флаг if it is still too long.

The карточка is committed with the пачка. See spec: Card, user stories 25–27.

**Blocked by:** 02

**Status:** resolved

- [x] Character rows are selected by longest-match over names and aliases, like `<glossary>`.
- [x] An empty or unparseable летописец answer is retried once, then the run stops with nothing committed for the пачка.
- [x] The plot limit (start ≈1.5K tokens) is set in the config.
- [x] The летописец and the shortening call are logged in `usage.jsonl` as separate steps.

## Answer

Implemented in `gu_pipeline/card.py` (card files `card-plot.txt` and `card-characters.txt`, format in `parse_row` / `Row.line`; the летописец answer format is in gu-prompts/05), `prompt.py` (translator `<card>`, `chronicler`, `plot_shrink`), `runner.py` (`_chronicle`, committed atomically with the пачка) and `config.py` (`plot_limit_tokens`, default 1500; the карточка is on when `[steps.chronicler]` is set and then needs `[steps.plot_shrink]`). Token estimate: 1 per CJK char, 1 per 3 other chars. Tests: `tests/test_card.py`, `tests/test_chronicler.py`. The role files `roles/chronicler.md` and `roles/plot_shrink.md` are inputs and are not written here.

Final review fix: the карточка (and the арбитр) is mandatory: a missing `[steps.chronicler]` / `[steps.arbiter]` is a startup config error unless `card = false` / `arbiter = false` is set. Only `term_check` and `note_review` are plain toggles.

Contract (gu-prompts/01): the летописец answer format is unchanged and now lives in gu-prompts/05 with an example; the module docstring is removed.
