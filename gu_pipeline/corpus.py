from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

HANZI = re.compile(r"[㐀-䶿一-鿿豈-﫿\U00020000-\U0002fa1f]")


@dataclass(frozen=True)
class Chapter:
    volume: int
    number: int          # local number inside the volume (the file name)
    global_number: int   # 1..2334 over the whole novel
    title: str           # zh title without `## 第N节：`
    paragraphs: list[str]
    hanzi: int           # Chinese characters in title and paragraphs
    path: Path | None = None


def _title(line: str) -> str:
    line = line.lstrip("#").strip()
    m = re.match(r"第[^：:]*节[：:]\s*(.*)$", line)
    return m.group(1).strip() if m else line


CUT_DIR = "original-cut"


# `original-cut/volume N/M.md`, next to the оригинал folder, replaces that глава for every step: scenes the engine
# refuses to translate are swapped there for a marked Russian summary. The оригинал itself stays untouched.
def load(root: Path | str = "original") -> list[Chapter]:
    root = Path(root)
    volumes = sorted((int(p.name.split()[-1]), p) for p in root.glob("volume *") if p.is_dir())
    out: list[Chapter] = []
    for vol, vdir in volumes:
        for n, path in sorted((int(p.stem), p) for p in vdir.glob("*.md")):
            cut = root.parent / CUT_DIR / vdir.name / path.name
            path = cut if cut.exists() else path
            lines = path.read_text(encoding="utf-8").splitlines()
            title = _title(lines[0])
            paragraphs = [ln.strip() for ln in lines[1:] if ln.strip()]
            hanzi = len(HANZI.findall(title)) + sum(len(HANZI.findall(p)) for p in paragraphs)
            out.append(Chapter(vol, n, len(out) + 1, title, paragraphs, hanzi, path))
    return out
