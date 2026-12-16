# Place-name capitalization is inconsistent; style.md has no rule

Status: ready-for-human
Type: task

## Problem

`style.md` (section on names) has no rule for capitalizing multi-word place names, and `termbase.txt` is inconsistent:

- Rosenthal-style (generic word lowercase, proper part capitalized): «озеро Осколков Звёзд», «озеро Драконьей Чешуи», «материк Облачного Покрова».
- Other patterns: «Море алых цветов» (changed by hand from «Море Алых Цветов» in commit 652a710), «область Ледяных течений», «Воды мириад лесов», «Акулье море».

Translators pick whichever pattern they see, so the text drifts too.

## Proposed solution

Add a rule to `style.md` following Rosenthal (Справочник по правописанию, compound geographic names: all words capitalized except the generic term and function words — «мыс Доброй Надежды», «Берег Слоновой Кости»): the generic word is lowercase, every word of the proper part is capitalized.

- «море Алых Цветов»
- «область Ледяных Течений»
- «воды Мириад Лесов»

Then do a one-off sweep of the `место`/`организация` entries in `termbase.txt` and of the text.

The user decides the rule (including how to treat names where the generic word is part of the name, e.g. «Акулье море»).

## Acceptance

- `style.md` states the rule with examples.
- All `место`/`организация` entries in `termbase.txt` and the text follow it.
