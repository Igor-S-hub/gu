# A new term gets two renderings in one chapter: «деревня Ли» / «деревня Лицзя»

Status: needs-triage
Type: task

## Problem

In vol 4/245 the same village (李家村) is «деревня Ли» in paragraphs 19 and 21 and «деревня Лицзя» in paragraph 25. The termbase recorded «деревня Лицзя». Likewise 诗情海 was added as «Поэтическое море», next to the existing 诗情海域 → «Поэтические воды».

## Root cause

- `roles/translator.md` asks the translator to keep one ru per new term within the batch, but nothing checks that. The soft term check works against the termbase as it stood before the batch, so a term the batch itself introduces goes unchecked in that batch.
- First seen with claude-sonnet-5-5. Not checked whether gpt-6.2-sol batches have the same issue.

## Proposed solution

- After parsing, register the batch's `<new_terms>` and run the soft term check again over the batch, so that every occurrence of a new zh must carry its new ru.
- Fix vol 4/245.

## Acceptance

Test: a batch whose `<new_terms>` lists `李家村 — деревня Лицзя`, and whose paragraphs contain 李家村 rendered as «деревня Ли», produces a soft finding for that paragraph.
