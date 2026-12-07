# 13: Ядро per volume, computed by the script

**What to build:** the script computes the ядро of the термбаза per volume instead of reading a `core` flag. For a volume, the ядро is the `core_size` current entries (config, default 15) whose zh or an alias occurs in the most глав of that volume's оригинал; ties go to the higher total count. It is computed at the first пачка of the volume and kept for the whole volume: a пачка never crosses a volume, so the stable prefix (`style.md` + ядро) stays cacheable. Every step that gets the core today (переводчик, правка) gets the ядро of its глава's volume.

A command `core <volume>` prints the ядро of that volume for the human's veto, in Russian: `zh — ru — тип — примечание — в скольких главах тома`. A veto is a hand edit of the termbase before the volume starts; after chapters are translated, it is a variant change through the арбитр path (old entry `устаревший`, ретроправка).

**Why:** the human's decision in gu-prompts/08 (Q8). A novel-wide ядро picks late-volume terms (仙道杀招 first appears at 3/184) that early chapters never meet; a per-volume ядро also includes terms added by пополнение in earlier volumes, which the затравка agent cannot know.

**Changes resolved work:** gu-pipeline/06 (the `core` field of `termbase.txt` and `Termbase.core()`); the spec's Termbase "Core flag" line; gu-translation/06 ("ядро из 10–20 сквозных терминов" picked by the agent).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The `core` field is gone from the format; a file that still has it loads (the field is ignored) or the migration is stated.
- [ ] The ядро is the same for every пачка of a volume, and the message prefix up to the found terms is byte-identical across those пачки.
- [ ] `core <volume>` prints the Russian veto list.
- [ ] `core_size` is in `pipeline.toml`.
- [ ] The spec and gu-pipeline/06 are updated.
