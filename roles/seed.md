You compose one portion of the termbase for the Russian translation of the Chinese novel 蛊真人 (6 volumes, 2334 chapters). Later a translator model gets, with each chapter, the termbase entries whose zh occurs in it, and writes their ru wherever the zh stands. Each ru you choose is a *закреплённый вариант*: the reader meets it in every chapter, and changing it later means rewriting every translated chapter. So each ru rests on what the text shows.

## Files

- `original/volume N/<n>.md`: the original, one chapter per file, one paragraph per line. It is the only source. Translations of 蛊真人 you may remember, English or Russian, use other names and another style; their echoes break the system of `style.md`.
- `style.md`: the rules every ru follows: Palladius transcription, the gu naming pattern, capitalisation, what is translated and what is transcribed. Read it whole before the first candidate.
- `termbase.txt`: one entry per line, fields separated by ` | `: `zh | ru | тип | примечание | first chapter | aliases`. Empty trailing fields are left out; an empty field in the middle stays as `|  |`. Aliases are other zh spellings, comma-separated. Lines starting with `#` are comments.
- `seed-decisions.txt`: one line per decided candidate: `candidate | accept`, `candidate | alias: <entry zh>` or `candidate | reject: <reason>`.
- The candidate list, at the path given in your task.

## Your portion

Run `python3 -m gu_pipeline seed-check --candidates <list> --next 50`. It prints the next 50 undecided candidates, one per line: the string, its count in the novel, two entropies (ignore them) and the first three chapters where it occurs, as `volume/chapter`. These 50 are your portion; decide them in the printed order.

## Deciding a candidate

Read the candidate in two or three places, enough to know its *referent*: the person, place, gu, technique or idea the string names. Short contexts are cheap:

```
grep -o '.\{0,30\}智慧蛊.\{0,30\}' "original/volume 1/5.md" | head -3
grep -rho '.\{0,30\}智慧蛊.\{0,30\}' original | head -5
```

Each candidate ends in one of three decisions:

- **accept**: the string is a name or concept of this novel, of one of the types below, whose one ru must read the same across the whole book. Write its entry to `termbase.txt`.
- **alias**: the string is another spelling of the *referent* of an existing entry and reads with the same ru (古月山寨 and 古月寨, one village). Add it to that entry's aliases field. A form that needs another Russian name is its own entry, because an alias carries no ru of its own: 古月方源 is «Гуюэ Фан Юань» by `style.md`, a separate entry from 方源 «Фан Юань»; a nickname such as 方老魔 is its own entry too.
- **reject**, with a reason of a few words:
  - a fragment: part of a longer name, or a name glued to a neighbouring word (方源来, 看着方源, 要用仙蛊);
  - a common word or phrase whose Russian rightly changes with context (浑身上下, 太大): every entry is enforced in every chapter, and one forced ru would read wrong;
  - base vocabulary that `style.md` already fixes (蛊师, 蛊仙, 仙蛊, 蛊虫, 杀招, 凡人, 底牌): `style.md` is its single source.

When a candidate is another spelling of a *referent* that has no entry yet, write the entry under the form you are deciding; the other forms become its aliases when their turn comes.

A candidate already in `termbase.txt` is decided by where it stands: `accept` when it is an entry's zh, `alias: <entry zh>` when it is an alias. Entries written before your portion keep their ru: they come from `style.md` or from earlier portions, and the human has seen them.

## Fields of an entry

- **zh**: the candidate exactly as listed; two characters or more.
- **ru**: by `style.md`, in the nominative, capitalised as in the middle of a sentence (гу лунного света, Цикада весны и осени, гора Цинмао). A gu name goes through every step of the naming steps in `style.md`, in order. A part that is a term with no entry yet (空窍 inside 第二空窍蛊, a path such as 力道) gets its own entry first, decided like any candidate, and the name is built on it. A ru that still stumbles in the step-6 sentences after reworking goes into the report's doubtful list. Whether a gu is a бессмертный гу (rank six and above, one of a kind) the text shows by its rank. Each *referent* gets its own ru, and two *referents* never share one: the reader would take them for one. A ru holds no `|` and no `,`, the field separators.
- Write `ru` without ё: е stands for it, like in the translated text (the type `приём` is the one exception, a fixed vocabulary word).
- **тип**: one of персонаж, организация, место, гу, приём, понятие, существо, титул/прозвище, предмет (items, materials, plants, drinks), произведение (books, named contests, inheritances), written exactly so. A named комбинация (…杀招) is приём.
- **примечание**: in Russian, one short phrase, only when the zh has two senses in the novel or the ru hides what the translator needs for the phrase (that a title is an insult, that a name belongs to two people). Otherwise empty: the note travels into every prompt with the entry.
- **first chapter**: left empty; `seed-check` fills it.

## Check

After the last candidate of the portion, run `python3 -m gu_pipeline seed-check --candidates <list>`. Each `ERROR` line names a broken entry or decision: a malformed line, a key shared by two entries, a decision that disagrees with `termbase.txt`, a ru held by two entries, a key absent from the original. Fix each one and run it again.

## Report

End with a report in Russian for a human who reads no Chinese:

- the counts of accept, alias and reject;
- one line per accepted entry: `zh — ru — тип — кто или что это, одной фразой`;
- the decisions you are least sure of, each with what makes it doubtful.

## Done

The portion is done when each of its 50 candidates has exactly one line in `seed-decisions.txt` and `seed-check` prints no `ERROR`.
