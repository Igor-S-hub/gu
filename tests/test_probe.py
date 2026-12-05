"""Probe: one глава, empty карточка, nothing merged; output outside tracked state."""

import json
import subprocess

import pytest

from gu_pipeline import engine, runner
from test_run_loop import chapters, commits, good_answer, repo, no_real_codex  # noqa: F401


def snapshot(root):
    files = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file() and p.name != "usage.jsonl"}
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout
    return files, head


def logging_fake(answers, seen):
    def call(inv, usage_path, extra=None):
        seen.append(inv)
        res = engine.Result(answers.pop(0), "sid-p", engine.Tokens(10, 0, 5, 1), 0, 1.0)
        engine.append_usage(usage_path, inv, res, extra)
        return res
    return call


def test_probe_leaves_termbase_card_queue_and_git_untouched(repo):
    root, cfg = repo
    (root / "termbase.txt").write_text("标题 | Цикада | гу | нота | 1\n", encoding="utf-8")
    (root / "arbiter-queue.txt").write_text("", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "tb"], cwd=root, check=True)
    before = snapshot(root)
    chs = chapters()
    seen = []
    path = runner.probe(cfg, chs, root, 1, 2, call=logging_fake([good_answer(chs[1:2])], seen))
    assert path == root / "probe-output/volume 1/2.md" and "Абзац 1." in path.read_text()
    assert snapshot(root) == before and commits(root)[0] == "tb"
    assert not (root / "translation").exists() and not (root / "plot.md").exists()
    assert "标题" in seen[0].stdin  # the current termbase is used


def test_probe_calls_are_marked_in_usage(repo):
    root, cfg = repo
    chs = chapters()
    runner.probe(cfg, chs, root, 1, 1, call=logging_fake([good_answer(chs[:1])], []))
    recs = [json.loads(ln) for ln in (root / "usage.jsonl").read_text().splitlines()]
    assert recs and all(r["probe"] is True for r in recs)


def test_probe_hard_failure_writes_nothing(repo):
    root, cfg = repo
    chs = chapters()
    bad = good_answer(chs[:1]).replace("Абзац 2.", "Абзац 蛊.")
    with pytest.raises(runner.HardStop):
        runner.probe(cfg, chs, root, 1, 1, call=logging_fake([bad], []))
    assert not (root / "probe-output").exists()
