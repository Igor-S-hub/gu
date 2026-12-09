from gu_pipeline import candidates
from gu_pipeline.corpus import Chapter


def test_rank_finds_gu_term_and_suppresses_nested():
    lefts = "甲乙丙丁戊己庚辛"
    rights = "壬癸子丑寅卯辰巳"
    text = "".join(f"{lefts[i]}白豕蛊{rights[i]}" for i in range(8))
    chs = [Chapter(1, 1, 1, "题", [text], len(text))]
    cands, _ = candidates.rank(chs, min_freq=3)
    terms = [c.text for c in cands]
    assert "白豕蛊" in terms and "豕蛊" not in terms
    assert candidates.render(cands, {}).count("1/1") >= 1
