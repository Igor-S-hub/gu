"""Тесты ChunkedRequest — итерируемого LLM-запроса."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from chunker import Chunk, ChunkedRequest, TextChunker


def make_chunks(n: int) -> list[Chunk]:
    return [
        Chunk(content=f"абзац {i}", context="", index=i, total=n)
        for i in range(n)
    ]


def simple_formatter(chunk: Chunk) -> str:
    return f"[{chunk.index + 1}/{chunk.total}] {chunk.content}"


# ── Базовое поведение ─────────────────────────────────────────────────────────

class TestChunkedRequestBasic:
    def test_len(self):
        req = ChunkedRequest(make_chunks(3), simple_formatter)
        assert len(req) == 3

    def test_total_property(self):
        req = ChunkedRequest(make_chunks(2), simple_formatter)
        assert req.total == 2

    def test_index_before_iteration(self):
        req = ChunkedRequest(make_chunks(1), simple_formatter)
        assert req.index == -1

    def test_iteration_advances_index(self):
        req = ChunkedRequest(make_chunks(3), simple_formatter)
        indices = [r.index for r in req]
        assert indices == [0, 1, 2]

    def test_iteration_returns_self(self):
        req = ChunkedRequest(make_chunks(2), simple_formatter)
        collected = list(req)
        assert all(r is req for r in collected)

    def test_current_returns_formatted_prompt(self):
        req = ChunkedRequest(make_chunks(3), simple_formatter)
        next(req)  # advance to chunk 0
        assert req.current() == "[1/3] абзац 0"

    def test_current_does_not_advance(self):
        req = ChunkedRequest(make_chunks(3), simple_formatter)
        next(req)
        first = req.current()
        second = req.current()
        assert first == second
        assert req.index == 0

    def test_full_iteration(self):
        chunks = make_chunks(3)
        req = ChunkedRequest(chunks, simple_formatter)
        prompts = [r.current() for r in req]
        assert prompts == ["[1/3] абзац 0", "[2/3] абзац 1", "[3/3] абзац 2"]

    def test_stop_iteration(self):
        req = ChunkedRequest(make_chunks(2), simple_formatter)
        next(req)
        next(req)
        with pytest.raises(StopIteration):
            next(req)

    def test_single_chunk(self):
        req = ChunkedRequest(make_chunks(1), simple_formatter)
        results = [r.current() for r in req]
        assert results == ["[1/1] абзац 0"]


# ── Retry-семантика ───────────────────────────────────────────────────────────

class TestChunkedRequestRetry:
    def test_retry_same_prompt(self):
        """current() повторяет тот же промпт без продвижения — для retry."""
        req = ChunkedRequest(make_chunks(3), simple_formatter)
        next(req)
        normal = req.current()
        retry = "RETRY: " + req.current()
        # индекс не сдвинулся
        assert req.index == 0
        assert "абзац 0" in normal
        assert "абзац 0" in retry

    def test_retry_then_advance(self):
        """После retry можно продолжить итерацию с следующего чанка."""
        req = ChunkedRequest(make_chunks(3), simple_formatter)
        next(req)
        _ = req.current()  # retry
        next(req)          # advance
        assert req.index == 1
        assert "абзац 1" in req.current()


# ── Интеграция с TextChunker ──────────────────────────────────────────────────

class TestChunkedRequestWithTextChunker:
    SYSTEM = "Translate Chinese to Russian."
    TEXT_MULTI = "\n\n".join(f"段落 {i} " * 80 for i in range(10))  # много CJK

    def _make_request(self, text: str, max_chunk_tokens: int = 200) -> ChunkedRequest:
        chunker = TextChunker(
            num_ctx=4096,
            system_prompt=self.SYSTEM,
            output_ratio=2.0,
            max_chunk_tokens=max_chunk_tokens,
        )
        chunks = chunker.make_chunks(text)
        return ChunkedRequest(chunks, simple_formatter)

    def test_short_text_single_chunk(self):
        req = self._make_request("короткий текст")
        assert len(req) == 1

    def test_long_text_multiple_chunks(self):
        req = self._make_request(self.TEXT_MULTI)
        assert len(req) > 1

    def test_all_chunks_iterable(self):
        req = self._make_request(self.TEXT_MULTI)
        n = len(req)
        prompts = [r.current() for r in req]
        assert len(prompts) == n
        assert all(isinstance(p, str) and p for p in prompts)

    def test_current_prompt_contains_content(self):
        req = self._make_request(self.TEXT_MULTI)
        for r in req:
            assert "段落" in r.current()


# ── num_predict в StageConfig ─────────────────────────────────────────────────

class TestNumPredict:
    def test_draft_num_predict(self):
        from stages.draft import DraftStage
        cfg = DraftStage()
        # max_chunk_tokens=1000, output_ratio=2.0, margin=1.2
        assert cfg.num_predict == int(1000 * 2.0 * 1.2)

    def test_base_num_predict(self):
        from stages.edit import EditStage
        cfg = EditStage()
        # max_chunk_tokens=2000, output_ratio=1.0, margin=1.2
        assert cfg.num_predict == int(2000 * 1.0 * 1.2)
