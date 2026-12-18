# Set idioms translated word for word (claude-sonnet-5-5)

Status: needs-info
Type: task

## Problem

`style.md:33,40` requires set phrases and worn idioms to be rendered by meaning. Vol 4/244–247 has word-for-word calques:

- «родился с золотым ключом во рту» (Russian: с серебряной ложкой во рту)
- «спрятал иглу в вате»
- «Небо не предскажет бури»
- «нежно рявкнула»
- «увяз в деле и мыслит мутно»

## Root cause

- The translator does not follow the idiom rules. Calques also occur in chapters translated by gpt-6.2-sol; it is unproven whether they are more frequent with claude-sonnet-5-5.
- note_reviewer catches calques only at arbiter boundaries (`arbiter_period = 50`), so they sit in the text until boundary 900.

## Needs info

- Count calques in a gpt-6.2-sol sample (e.g. vol 4/240–243) and compare with 244–247. Act only if the frequency differs.
- Check whether note_reviewer at boundary 900 fixes the examples above.

## Acceptance

Decided after the comparison.
