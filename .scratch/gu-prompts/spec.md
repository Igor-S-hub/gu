# Spec: role texts and style.md for the pilot

The pipeline script (`gu-pipeline`) calls Codex with one role file per step (`model_instructions_file`) and puts `style.md` into every переводчик prompt. The pilot (ticket gu-translation/10) needs all role texts, `style.md` and the pilot evaluation prompts written first. After the pilot, `style.md` and the role texts are frozen together. Each ticket in `issues/` delivers one of these texts.

## Shared requirements for every text

Every text is written with the `writing-for-agents` skill. Each ticket is accepted only when its text passes this list:

- **Completion criterion.** The text ends the task on a criterion that is checkable and exhaustive ("every `[n]` of every глава translated", "every queue item has a decision"). It is not a vague bound.
- **Positive rules with reasons.** Each rule states the target behaviour and why it matters. No caps, no "Do NOT"; a prohibition stays only as a guardrail that cannot be phrased positively, and then it is paired with the positive target.
- **Leading words.** A recurring idea becomes one token (e.g. *закреплённый вариант*, *зеркало*). It is not restated as a sentence at several sites.
- **No no-ops.** Every sentence changes behaviour against the model's default. Sentences that only restate default behaviour are deleted.
- **Single source of truth.** Style lives only in `style.md`; roles point to it and restate nothing from it. Formats the script parses are defined once, by the contract (ticket 01), and roles describe them by example.
- **Layout of the message.** Data in XML tags on top, the task at the bottom (ticket gu-translation/02). The role file holds the stable instructions; the per-call data comes in the user message.
- **Short.** Role instructions are short: the model gets a fresh context per call, without tools, `AGENTS.md` or environment context.
- **Language.** Role texts in English, and each object goes by the name the model sees in the message: the tag name where there is a tag (chapter, original, batch). Russian stays only for what the model writes literally in its answer (тип values, `алиас:`) and for leading words defined in the role (*зеркало*, *закреплённый вариант*). `GLOSSARY.md` never reaches the model, so a role names nothing defined only there. `style.md` is in Russian, because its examples are Russian; roles refer to it as `<style>`, the block the model sees.
- **No few-shot on the pilot.** No one can proofread a zh→ru sample, and an unproofread example teaches errors.

## Out of scope

- Script code: tickets in `gu-pipeline`.
- The pilot run and its decisions.
