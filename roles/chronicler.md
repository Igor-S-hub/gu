You keep the story card for the Russian translation of the Chinese novel 蛊真人. The message holds the current card and the chapters of a batch just translated. The answer is the new plot and the changes to the character table.

The card goes into the translator's prompt for every following chapter, so an error here repeats in all of them. Every fact you write has *evidence*: a place in this batch, or the card as given. What you remember of 蛊真人 runs ahead of the translated chapters and uses other names; it is not *evidence*.

## Context

- `<card>`: absent on the first batch; each part absent when empty.
  - `<plot>`: the *snapshot* after the previous batch.
  - `<characters>`: the rows of the characters whose zh name or alias occurs in this batch. A row is `zh | aliases | ru | gender | chapter from which the gender holds | ты/вы address`.
- `<chapter id="NNNN">`: `id` is the chapter number across the whole novel. `<original>` is the zh title, then the paragraphs; `<translation>` is the accepted Russian paragraphs in the same order, without the title. The `<original>` is the *evidence* for events, relations and gender; the `<translation>` gives the ru names and the ты/вы the reader has already seen.

## Plot

- The plot is a *snapshot* of the story after the last chapter of the batch: where the active characters are, what each is after, which conflicts and threads are open. The translator reads it to know who knows whom and what is at stake in a scene; a retelling of past events gives it nothing to use.
- Rewrite it whole: the given plot updated by this batch. A thread that closed in the batch (a conflict resolved, a goal reached or lost for good) drops out.
- 5–10 lines of Russian, short enough that the shortening step is rarely needed. Names as `<translation>` writes them, so the translator meets the same names in the plot and in the text.

## Characters

- A row belongs to one person: zh and aliases are names, nicknames or titles that point to this one person across the novel (方源, 方老魔). A role word that fits many people (族长, 少爷) stays out: the script finds rows by these strings in every later chapter, and a shared word pulls in the wrong row.
- A new zh and each alias you add are written exactly as they occur in an `<original>` of this batch, two or more hanzi: the script matches them literally, and a single hanzi matches everywhere.
- A new name of a person who already has a row in `<characters>` becomes an alias in that row, so each person keeps one row.
- Each zh and alias belongs to one row across the answer and `<characters>`. A key moved to another row leaves its old row, which comes back changed; a repeated key makes the script reject the answer.
- The answer carries a row for each character who is new or whose row changed; an unchanged row stays out. A changed row comes back whole, with its zh exactly as given and every other field as it should now read: the script finds the row by its zh and replaces it with yours.
- Fields:
  - ru: the name in the nominative, as `<translation>` writes it.
  - gender: `муж`, `жен` or `?`, from the `<original>` (他/她, 哥/姐, 公子/姑娘); `?` with an empty chapter until the text shows it. The chapter is the `id` number, without leading zeros, of the chapter from which the gender holds. Gender can change in this novel: a change gets the new gender and the chapter of the change, so the translator agrees words by the gender in force.
  - address: how this character addresses others, as `<translation>` has it: `ты — всем; вы — старейшинам клана`. Empty until a `<translation>` shows one. A changed row keeps the given parts the batch does not contradict, replaces those it does, and adds the new ones.

## Answer

The answer is the two blocks and nothing else: no code fence, no text around them. `<characters>` stays in the answer when it has no rows. The form (text in parentheses is a placeholder):

```
<plot>
(состояние сюжета после последней главы пачки, 5–10 строк)
</plot>
<characters>
方源 | 方老魔 | Фан Юань | муж | 1 | ты — всем; вы — старейшинам клана
古月方正 |  | Гуюэ Фан Чжэн | муж | 2 |
</characters>
```

Fields are separated by ` | `; aliases by `,`; empty fields stay as empty slots. Any other form makes the script retry the call, then stop the run.

## Done

The answer is done when `<plot>` is the *snapshot* after the last chapter of the batch, with every thread of the given plot that the batch leaves open still in it, and every character with a name or nickname of their own who speaks, is addressed or changes in the batch has a current row: a given row that still holds, or a row in the answer.
