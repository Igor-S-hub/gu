# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

5-stage literary translation pipeline for the Chinese novel «蛊真人» (Gu Zhen Ren) into Russian. Goal: professional, literary-quality translation.

**Genre:** Xianxia (仙侠) — Chinese cultivation fantasy / web novel. The world is built around «гу» (蛊) — mystical parasitic insects used by practitioners as weapons, tools, and power sources. Terminology is dense: cultivation ranks, Gu names, clan hierarchies, and cosmological concepts all require consistent translation per `glossary.md`. The prose style is web-novel: episodic chapters, direct narration, occasional inner monologue.

**Pipeline philosophy:** Each stage models a specific role in professional literary translation:

- **Draft** — translator (accuracy, completeness, literal fidelity to source)
- **Edit** — self-editing author (fluency, removing Chinese calques)
- **Verify** — comparative editor (produces a discrepancy *report*, not a new translation — comparing original vs draft paragraph by paragraph)
- **Literary** — literary editor (prose quality, imagery, rhythm)
- **Proofread** — proofreader (grammar, typography, term consistency)

## Commands

```bash
# Run tests (ALWAYS use .venv)
.venv/bin/python -m pytest tests/

# Run a single test
.venv/bin/python -m pytest tests/test_book_translate.py::TestParser::test_stage_draft

# Run pipeline — single chapter
.venv/bin/python scripts/book-translate.py --stage draft --volume 1 --chapter 1

# Run pipeline — batch (chapters 1–10 of volume 1)
.venv/bin/python scripts/book-translate.py --stage draft --volume 1 --from 1 --to 10

# Run full pipeline on a chapter
.venv/bin/python scripts/book-translate.py --stage full --volume 1 --chapter 1

# Resume interrupted batch
.venv/bin/python scripts/book-translate.py --stage draft --volume 1 --resume
```

## CRITICAL RULES — File Access

**DO NOT read files from `original/` or `translated/` without explicit user request.**
These directories contain the raw source text and final output. Reading them consumes unnecessary context. All statistics you need are in this file.

**DO NOT read stage output files** (`stages/draft/`, `stages/edit/`, etc.) without explicit user request.

Use `scripts/paths.py` to understand path conventions; use `progress.json` to check processing status.

## Environment

**Python:** Always use `.venv/bin/python` — never system `python` or `python3`. When writing new scripts, run them with `.venv/bin/python script.py`.

Write pytest tests instead of manual `print`-based checks. New logic → new test in `tests/`.

**Ollama:** The pipeline requires a running Ollama instance with `qwen2.5:32b` available. `scripts/llm.py` auto-starts Ollama if it's not running and auto-pulls the model if missing. No manual setup needed beyond having Ollama installed.

## Hardware

- **OS:** Ubuntu 24.04.4 LTS
- **CPU:** AMD Ryzen 5 3600 × 12
- **RAM:** 64 GiB
- **GPU:** NVIDIA RTX 3060 Ti, **16 GiB VRAM**

`qwen2.5:32b` at Q4_K_M quantization requires ~19 GB — slightly exceeds VRAM, so Ollama offloads ~3 GB of layers to RAM. The model runs but slower than full-GPU. Do not suggest larger models or parallel pipeline instances. If recommending a model that fits fully in VRAM, the ceiling is ~14B parameters at Q4.

## Architecture

### Pipeline Flow

```
original/{volume}/{chapter}.md
    → [Stage 1: draft]  → stages/draft/{volume}/{chapter}.md
    → [Stage 2: edit]   → stages/edit/{volume}/{chapter}.md
    → [Stage 3: verify] → stages/verify/{volume}/{chapter}.md
    → [Stage 4: literary] → stages/literary/{volume}/{chapter}.md
    → [Stage 5: proofread] → translated/{volume}/{chapter}.md
```

### Key Files

| File | Role |
|------|------|
| `scripts/book-translate.py` | CLI entry point, orchestrates all stages |
| `scripts/stages/base.py` | Abstract `StageConfig`: model, temp, system prompt, output_ratio |
| `scripts/stages/draft.py` | Stage 1 — literal CN→RU (temp=0.3, ctx=16K) |
| `scripts/stages/edit.py` | Stage 2 — self-edit without original (temp=0.4) |
| `scripts/stages/verify.py` | Stage 3 — paragraph verification vs original (temp=0.1, ctx=32K) |
| `scripts/stages/literary.py` | Stage 4 — prose quality (temp=0.6) |
| `scripts/stages/proofread.py` | Stage 5 — final grammar/typography (temp=0.1) |
| `scripts/chunker.py` | Splits chapters into LLM-sized chunks with context carry-over |
| `scripts/llm.py` | Ollama HTTP wrapper (auto-starts service, auto-pulls models) |
| `scripts/paths.py` | Path helpers: `original_path()`, `stage_path()`, `final_path()` |
| `glossary.md` | Term/name dictionary (Chinese → Russian), loaded per chapter |
| `progress.json` | Tracks which stages are complete per chapter |

### LLM

All stages use `qwen2.5:32b` via Ollama. Stage 3 (verify) uses 32K context to fit original + translation simultaneously; all others use 16K. `TextChunker` handles chapters that exceed the context window, with Unicode-aware token estimation (CJK=1 char/token, Cyrillic=2, Latin=4) and context carry-over between chunks.

### Glossary

`glossary.md` is loaded per-chapter and injected into stage prompts. Format for new entries:

```markdown
### Category Name

- 汉字 — Русский термин
```

Categories: Characters, Clans and factions, Cultivation system, Aptitude, Notable Gu, Social terms, World. Add new terms to the appropriate category. Never transliterate terms that already have an established translation in the glossary.

## Source Text Statistics

Total: **2,334 chapters across 6 volumes, 7,738,035 chars**

| Volume | Chapters | Total chars | Min (chapter) | Max (chapter) | Median |
|--------|----------|-------------|---------------|---------------|--------|
| 1 | 199 | 639,995 | 2,165 (ch5) | 4,662 (ch108) | 3,281 |
| 2 | 206 | 703,932 | 3,163 (ch123) | 6,452 (ch72) | 3,303 |
| 3 | 244 | 840,671 | 2,282 (ch66) | 7,237 (ch186) | 3,317 |
| 4 | 372 | 1,250,628 | 2,181 (ch238) | 5,402 (ch294) | 3,294 |
| 5 | 945 | 3,080,004 | 1,807 (ch533) | 5,782 (ch862) | 3,271 |
| 6 | 368 | 1,222,805 | 2,134 (ch21) | 6,579 (ch238) | 3,314 |

**Overall median: 3,292 chars/chapter. Overall min: 1,807. Overall max: 7,237.**

All chapter files are at `original/volume N/{number}.md` (1-indexed, no leading zeros).
