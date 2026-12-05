"""Batcher: greedy пачки of consecutive глав of one volume within `batch_hanzi`, at least one глава."""

from __future__ import annotations

from .corpus import Chapter


def batches(chapters: list[Chapter], batch_hanzi: int) -> list[list[Chapter]]:
    out: list[list[Chapter]] = []
    total = 0
    for ch in chapters:
        if out and out[-1][0].volume == ch.volume and total + ch.hanzi <= batch_hanzi:
            out[-1].append(ch)
            total += ch.hanzi
        else:
            out.append([ch])
            total = ch.hanzi
    return out
