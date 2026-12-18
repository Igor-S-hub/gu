# Translator writes `: — ` instead of `: «…»` after the author's words

Status: needs-triage
Type: task

## Problem

`style.md:23` requires a reply or thought that follows the author's words to go in guillemets: `Фан Юань спросил: «Где изначальные камни?»`. Since the translator moved from `gpt-6.2-sol` to `claude-sonnet-5-5` (commit b1fe776), the new translator writes a dash after the colon instead: `сказал он: — …`.

Count per chapter, vol 4:

| chapters | engine | `: «` | `: — ` |
|---|---|---|---|
| 239–243 | gpt-6.2-sol | 6–21 | 0 |
| 244 / 246 / 247 | claude-sonnet-5-5 | 0 | 16 / 2 / 9 |

## Root cause

- The prompt didn't change between the two runs: `prompt.translator` sends `style.md` in the user message, and the role file is the same. Only the model changed.
- The rule is enforced only through the prompt, and the new model does not follow it. It is one line among ~60 in `<style>`, and `: — ` is a common habit of translated Russian prose.
- No check catches the pattern, so `checks.soft` raises no remark and pravka never runs on it.

## Proposed solution

- Add a soft check that flags `: — ` inside a paragraph (author's words followed by a dashed reply) and sends the paragraph to pravka.
- Move the dialogue rule higher in `<style>`, or repeat it in `roles/translator.md` with a wrong/right pair.
- Fix vol 4/244–247 by hand or with retropravka.

## Acceptance

- Test: a paragraph containing `сказал он: — Текст.` produces a soft finding, and pravka rewrites it to `сказал он: «Текст.»`.
- `grep -c ': — '` over vol 4/244–247 returns 0.
