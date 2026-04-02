---
name: gpt-draft
description: Translate one chapter from Chinese to Russian as stage 1 of this repository's two-stage translation workflow. Use when the user asks for `gpt-draft volume N chapter M` or otherwise wants a source-faithful first-pass translation for a single chapter. Read `original/volume N/M.md` and `glossary.md`, produce a complete Russian draft with strict paragraph preservation, glossary compliance, and exact preservation of quantities, scale, intensity, and factual detail, then save only the Russian result to `gpt/stages/draft/volume N/M.md`.
---

# GPT Draft

1. Parse `volume <n> chapter <m>` from the request. If either number is missing, ask only for the missing number(s).

2. Read these files before translating:
   - `glossary.md`
   - `original/volume <n>/<m>.md`

3. Translate as a professional literary translator from Chinese to Russian who specializes in xianxia. This is a draft pass: completeness, factual accuracy, and scale fidelity are more important than polish.

4. Follow these output rules without exception:
   - translate every paragraph, every line of dialogue, every description, and every heading;
   - preserve the exact paragraph structure of the source;
   - preserve Markdown heading levels;
   - output Russian only;
   - leave no Chinese characters in the output, not even one;
   - use Cyrillic for all names and terms, never pinyin or Latin spellings.

5. Follow these translation rules:
   - convey the full meaning of each sentence without adding information or omitting details;
   - preserve each speaker's tone and speech register;
   - translate idioms and classical expressions by meaning, not word for word;
   - obey the glossary exactly for all established names and terms;
   - if a name, Gu, or concept is absent from the glossary, transliterate it phonetically into Cyrillic;
   - translate Chinese enumeration markers and numerals into natural Russian forms without changing the order of magnitude;
   - preserve every quantity exactly in meaning: exact numbers, approximate numbers, ranks, counts, multiplicity, duration, distance, frequency, and degree;
   - preserve scale words such as `数十`, `数百`, `数千`, `数万`, `数十万`, `百万`, `千万`, `亿` at the same magnitude in Russian;
   - if the source quantity is approximate, keep it approximate in Russian, but never weaken or inflate it;
   - preserve intensity and scope markers such as `满`, `尽`, `全部`, `无数`, `漫长`, `剧烈`, `沉重`, and similar language when they materially affect the force of the sentence;
   - convert `时辰` into modern time at `1 时辰 = 2 hours`;
   - determine gender from context and use correct Russian agreement.

6. Run a dedicated accuracy pass before saving, checking especially:
   - numbers and numeric idioms;
   - order-of-magnitude phrases;
   - time, distance, and duration expressions;
   - words that intensify or shrink the scale of an action.

7. Example of the required fidelity:
   - `屠杀了数十万人` must stay at the scale of `tens of thousands` / `hundreds of thousands` as dictated by the Chinese, and must never collapse to a smaller magnitude such as `десятки тысяч`, if the source says `数十万`.

8. Never do any of the following:
   - skip, merge, summarize, or compress paragraphs;
   - echo or quote the Chinese source text;
   - leave Chinese characters in parentheses, notes, or annotations;
   - deviate from glossary terms when the glossary already provides a translation;
   - soften, intensify, round off, or guess a quantity when the source is more specific.

9. Do not use legacy output folders from the old pipeline as either input or output. In this skill flow, the output path is always:
   - `gpt/stages/draft/volume <n>/<m>.md`

10. If the chapter is too large for one clean pass, process it sequentially in parts, then merge the parts into one final chapter file without notes or separators that were not in the source.

11. Save only the draft translation text to:
   - `gpt/stages/draft/volume <n>/<m>.md`
Create parent directories if needed.

12. Reply briefly with success or the blocking reason. Do not paste the chapter text into chat unless the user explicitly asks.
