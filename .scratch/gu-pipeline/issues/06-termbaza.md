# 06: Термбаза: load, glossary, merge

**What to build:**
- **Load.** The script loads the термбаза (the затравка produced outside the script) from a plain, diffable, line-oriented file. Fields: zh, ru, type, note, first chapter, aliases, status; the core flag marks entries for every prompt.
- **Prompt.** The переводчик prompt gets the core plus the entries found in the пачка as `<glossary>` lines `zh — ru` (with a note only where an entry has one). The stable part (`style.md` and the core) comes first.
- **Filter.** `<new_terms>` lines are dropped when their zh is not in that глава's оригинал, when they are single-character or when their type is outside the fixed list.
- **Merge.** The surviving lines are merged only when the пачка is accepted, and the first variant is fixed.
- **Arbiter queue.** A new zh whose ru is already taken and every `<term_objections>` entry go to the арбитр queue.

The термбаза is committed with the пачка. See spec: Termbase, user stories 9, 10, 22–24, 48.

**Blocked by:** 02

**Status:** resolved

- [x] Lookup is longest-first over zh keys and aliases, with no single-character keys.
- [x] Type, first chapter, aliases and status never reach the prompt.
- [x] Terms from a rejected (uncommitted) пачка never reach the термбаза or the queue.
- [x] The queue persists in git and survives a restart.
- [x] The file stays readable and editable by hand. A hand edit is picked up on the next пачка.

## Answer

Implemented in `gu_pipeline/termbase.py` (format documented in its docstring): `termbase.txt` with ` | `-separated fields `zh | ru | type | note | first | aliases | status | core`, `arbiter-queue.txt` with `chapter | kind | text`. Both live in the repo root; a missing file is an empty термбаза. Wired into `prompt.translator` (`<glossary>` right after `style.md`: core first, then found terms) and `runner` (the термбаза is re-read before every пачка, so hand edits are picked up). On acceptance the filtered new terms are appended to `termbase.txt` and objections and ru collisions to the queue, in the same commit as the пачка. A ru collision is only queued for the арбитр, not added to the термбаза; `load` rejects shared keys and single-character keys; an existing zh with a different ru is ignored (first variant fixed). Entries with status `устаревший` are not offered to the переводчик. Tests: `tests/test_termbase.py`.

Final review fix: a candidate whose ru is taken by another entry and whose zh contains, or is contained in, a key of that entry is queued with kind `alias` (suspected alias) instead of `collision`; neither is added to the термбаза.
