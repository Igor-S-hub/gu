# 06: Термбаза: load, glossary, merge

**What to build:**
- **Load.** The script loads the термбаза (the затравка produced outside the script) from a plain, diffable, line-oriented file. Fields: zh, ru, type, note, first chapter, aliases, status; the core flag marks entries for every prompt.
- **Prompt.** The переводчик prompt gets the core plus the entries found in the пачка as `<glossary>` lines `zh — ru` (with a note only where an entry has one). The stable part (`style.md` and the core) comes first.
- **Filter.** `<new_terms>` lines are dropped when their zh is not in that глава's оригинал, when they are single-character or when their type is outside the fixed list.
- **Merge.** The surviving lines are merged only when the пачка is accepted, and the first variant is fixed.
- **Arbiter queue.** A new zh whose ru is already taken and every `<term_objections>` entry go to the арбитр queue.

The термбаза is committed with the пачка. See spec: Termbase, user stories 9, 10, 22–24, 48.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Lookup is longest-first over zh keys and aliases, with no single-character keys.
- [ ] Type, first chapter, aliases and status never reach the prompt.
- [ ] Terms from a rejected (uncommitted) пачка never reach the термбаза or the queue.
- [ ] The queue persists in git and survives a restart.
- [ ] The file stays readable and editable by hand. A hand edit is picked up on the next пачка.
