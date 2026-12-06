# 05: Роли «летописец» и «сжатие сюжета»

**What to build:** two role files for the карточка: the летописец updates it after each accepted пачка; the сжатие shortens the plot when it exceeds the limit.

**Blocked by:** 01, 02

**Status:** ready-for-agent

Requirements for the летописец (sources: gu-translation/02, 05, 09; gu-pipeline/08):
- **Input:** the оригинал and translation of the пачка, the current plot, the character rows found in the пачка.
- **Plot:** rewritten whole each time, 5–10 lines, within the limit (start ≈1.5K tokens). It is a state for the next глав (who is where, open threads, goals), not a chronicle: finished threads drop out.
- **Character table:** new rows and edits to given rows, in the form of 01. Fields: zh name, aliases, ru, gender with the глава where it was established, ты/вы to other characters. ru names follow the термбаза and `style.md`. A gender change is recorded with its глава, not overwritten silently.
- **Why it matters.** An error in the карточка passes into every following глава; facts come from the оригинал of this пачка, not from guesses.
- **Completion criterion:** the plot covers the state after the last глава of the пачка; every character who speaks, is addressed or changes in the пачка has a current row.

Requirements for the сжатие:
- **Input:** the plot and the limit N tokens. **Output:** the plot ≤ N tokens.
- Keep what the next глав need (active threads, positions, relations), drop what is resolved.
- **Completion criterion:** the result fits N and loses no open thread.

- [ ] Both role files exist at the configured paths and follow 01 by example.
- [ ] A run on the first пачка of volume 1 returns a parsable plot and table changes.
- [ ] Passes the shared requirements in the spec.

## Contract

Built by `gu_pipeline/prompt.py` `chronicler` / `plot_shrink`, parsed by `gu_pipeline/card.py` `parse_answer`. Example text shows the form only.

**Летописец input** (once per accepted пачка, after the правка):

```
<card>
<plot>
(current plot)
</plot>
<characters>
方源 |  | Фан Юань | муж | 1 | ты — всем
</characters>
</card>

<chapter id="0001">
<original>
纵身亡魔心仍不悔
“方源，乖乖地交出春秋蝉，我给你个痛快！”
…
</original>
<translation>
— Фан Юань, отдай Весенне-осеннюю цикаду…
…
</translation>
</chapter>
<chapter id="0002">
…
</chapter>
```

- `<card>` holds the plot and the rows of the characters found in the пачка; absent when both are empty (the first пачка), each part absent when empty.
- `<original>`: the zh title, then the paragraphs, one per line, unnumbered. `<translation>`: the accepted paragraphs, no title, footnote marks kept.
- ru names come from the translation, which already follows the термбаза and `style.md`.

**Летописец output** (nothing but the two blocks):

```
<plot>
Фан Юань вернулся на пятьсот лет назад с помощью Весенне-осенней цикады …
</plot>
<characters>
方源 | 方老魔 | Фан Юань | муж | 1 | ты — всем; вы — старейшинам клана
古月方正 |  | Гуюэ Фанчжэн | муж | 2 |
</characters>
```

- `<plot>`: the whole new plot, non-empty.
- `<characters>`: one row per new or changed character, may be empty. Row: `zh | aliases | ru | gender | gender chapter | address`:
  - aliases are zh strings separated by `,` (may be empty);
  - gender is `муж`, `жен` or `?`;
  - gender chapter is the global глава number where the gender was established (may be empty);
  - address is free text on ты/вы (may be empty; the last field may be omitted).
- A row with a known zh replaces that row whole, so a changed row carries every field, not only the changed one. A new zh is appended. Rows are never deleted.
- zh and aliases have 2+ characters and are unique across the rows of the answer and the table.
- Anything else is unparseable: the call is retried once, then the run stops.

**Сжатие input:** `Shorten the plot to at most N tokens. Answer with the shortened plot only.`, then `<plot>…</plot>`.

**Сжатие output:** the plot text only, no tags. An empty answer keeps the old plot. A plot still over the limit (1 token per CJK character, 1 per 3 other characters) is a флаг (`plot_too_long`).
