from gu_pipeline import batcher, corpus
from gu_pipeline.corpus import Chapter


def ch(vol, n, hanzi):
    return Chapter(vol, n, 0, "t", ["p"], hanzi)


def test_batches_stay_in_one_volume_and_within_budget():
    chs = [ch(1, 1, 400), ch(1, 2, 400), ch(1, 3, 400), ch(2, 1, 100)]
    got = [[(c.volume, c.number) for c in b] for b in batcher.batches(chs, 1000)]
    assert got == [[(1, 1), (1, 2)], [(1, 3)], [(2, 1)]]


def test_oversized_chapter_gets_its_own_batch():
    chs = [ch(1, 1, 5904), ch(1, 2, 10)]
    assert [len(b) for b in batcher.batches(chs, 1000)] == [1, 1]


def test_load_indexes_original(tmp_path):
    for v, nums in {1: (1, 2), 2: (1,)}.items():
        d = tmp_path / f"volume {v}"
        d.mkdir()
        for n in nums:
            (d / f"{n}.md").write_text(f"## 第{n}节：标题{n}\n\n甲乙。\n\n丙。\n", encoding="utf-8")
    chs = corpus.load(tmp_path)
    assert [(c.volume, c.number, c.global_number) for c in chs] == [(1, 1, 1), (1, 2, 2), (2, 1, 3)]
    assert chs[0].title == "标题1" and chs[0].paragraphs == ["甲乙。", "丙。"]
    assert chs[0].hanzi == 5  # title 2 + paragraphs 3
    assert chs[0].path == tmp_path / "volume 1" / "1.md"


def test_cut_chapter_replaces_the_original(tmp_path):
    for d, text in (("original", "полный"), ("original-cut", "[Вырезано цензурой. Описание]")):
        (tmp_path / d / "volume 1").mkdir(parents=True)
        (tmp_path / d / "volume 1" / "2.md").write_text(f"## 第二节：乙\n\n{text}\n", encoding="utf-8")
    (tmp_path / "original" / "volume 1" / "1.md").write_text("## 第一节：甲\n\n一\n", encoding="utf-8")
    chs = corpus.load(tmp_path / "original")
    assert [(c.global_number, c.paragraphs) for c in chs] == [(1, ["一"]), (2, ["[Вырезано цензурой. Описание]"])]
