# 03: Доводка главы and the previous-chapter tail

**What to build:** the remaining mechanics on accepted глав:
- ё→е;
- orphan footnote marks and definitions removed, footnotes renumbered `[^1]…`.

In addition:
- the переводчик prompt gets the tail of the previous глава (last 2 paragraphs of the оригинал and of the translation);
- `run` takes a chapter range or a stop-after-N-глав limit.

See spec: Mechanics, user stories 8, 20.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] No ё in any written глава.
- [ ] Every `[^k]` mark has a definition and vice versa, and numbering is sequential from 1.
- [ ] The tail is taken from the committed previous глава, including across a пачка boundary. The first глава of the novel has no tail.
- [ ] `run` stops after the requested range or count, with everything committed.
