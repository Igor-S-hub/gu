# 03: Доводка главы and the previous-chapter tail

**What to build:** the remaining mechanics on accepted глав:
- ё→е;
- orphan footnote marks and definitions removed, footnotes renumbered `[^1]…`.

In addition:
- the переводчик prompt gets the tail of the previous глава (last 2 paragraphs of the оригинал and of the translation);
- `run` takes a chapter range or a stop-after-N-глав limit.

See spec: Mechanics, user stories 8, 20.

**Blocked by:** 02

**Status:** resolved

- [x] No ё in any written глава.
- [x] Every `[^k]` mark has a definition and vice versa, and numbering is sequential from 1.
- [x] The tail is taken from the committed previous глава, including across a пачка boundary. The first глава of the novel has no tail.
- [x] `run` stops after the requested range or count, with everything committed.

## Answer

Mechanics (ё->е in title, paragraphs and notes; orphan marks and definitions dropped; sequential `[^1]…`) already lived in `mechanics.render_md`; added a test for ё and orphan definitions. `prompt.translator` takes `previous=(chapter, translation)` and inserts a `<previous_chapter>` block (last 2 paragraphs of the оригинал, `---`, last 2 of the translation, footnote marks and definitions stripped) after `style.md` and before the mirror. `runner._previous` finds the глава before the пачка by `global_number` and reads its committed file, so it works across пачка boundaries; none for глава 1, and a stdout WARNING (no tail) if the file is missing. `run` gained `first`/`last` (CLI `--from N --to M`, global numbers) next to `--limit-chapters`.

Contract fix (gu-prompts/01): `<previous_chapter>` separates the оригинал and the translation with `<original>`/`<translation>` instead of `---`, like the летописец and правка input.
