# 08: Карточка and летописец

**What to build:** the two-part карточка.
- **Plot.** A few lines, rewritten whole by the летописец on every пачка.
- **Character table.** zh name, aliases, ru, gender with the глава it was established in, ты/вы forms of address. The table file has no size limit.
- **Prompt.** The переводчик prompt gets the plot plus the rows of characters found in the пачка.
- **Летописец.** It runs once per пачка after the правка. It gets the оригинал and translation of the пачка, the plot and the found rows, and returns the full new plot plus row additions and changes.
- **Plot limit.** An over-limit plot gets one "shorten to N" call, then a флаг if it is still too long.

The карточка is committed with the пачка. See spec: Card, user stories 25–27.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Character rows are selected by longest-match over names and aliases, like `<glossary>`.
- [ ] An empty or unparseable летописец answer is retried once, then the run stops with nothing committed for the пачка.
- [ ] The plot limit (start ≈1.5K tokens) is set in the config.
- [ ] The летописец and the shortening call are logged in `usage.jsonl` as separate steps.
