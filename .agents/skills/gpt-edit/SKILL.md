---
name: gpt-edit
description: Run stage 2 self-editing for one chapter in this repository's translation pipeline. Use when the user asks for `gpt-edit volume N chapter M` or otherwise wants the draft chapter smoothed into more natural Russian. Read `gpt/stages/draft/volume N/M.md` and `glossary.md`, improve fluency and natural Russian phrasing without changing meaning or paragraph structure, and save only the edited Russian text to `gpt/stages/edit/volume N/M.md`.
---

# GPT Edit

1. Parse `volume <n> chapter <m>` from the request. If either number is missing, ask only for the missing number(s).

2. Read these files before editing:
   - `glossary.md`
   - `gpt/stages/draft/volume <n>/<m>.md`

3. If the draft file does not exist, stop and say exactly which file is missing.

4. Work as a Russian-language editor reviewing your own draft translation. You do not have the Chinese original in this stage and must work only with the Russian text.

5. Improve the text in these ways:
   - remove Chinese calques and syntax that sounds translated rather than native Russian;
   - fix awkward phrasing and wooden sentence flow;
   - reduce mechanical repetition in nearby sentences;
   - make dialogue sound spoken rather than subtitled;
   - resolve confusing pronoun references where Russian needs clearer wording.

6. Do not change any of the following:
   - the meaning, facts, plot, or implied relationships;
   - the number of paragraphs;
   - fixed terminology from the glossary;
   - established character names;
   - the serious xianxia genre tone.

7. Return the complete edited chapter text, not notes, not a diff, and not a change list.

8. Do not read or write the legacy `stages/` folder for this skill flow. Use only:
   - input: `gpt/stages/draft/volume <n>/<m>.md`
   - output: `gpt/stages/edit/volume <n>/<m>.md`

9. Save only the edited chapter text to:
   - `gpt/stages/edit/volume <n>/<m>.md`
Create parent directories if needed.

10. Reply briefly with success or the blocking reason. Do not paste the chapter text into chat unless the user explicitly asks.
