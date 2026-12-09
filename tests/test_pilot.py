import json
import subprocess

from gu_pipeline import __main__ as cli
from gu_pipeline import pilot


def original(tmp):
    d = tmp / "original" / "volume 1"
    d.mkdir(parents=True)
    (d / "1.md").write_text("## 第一节：春秋蝉\n\n方源笑了。\n\n春秋蝉飞走。\n", encoding="utf-8")
    (d / "2.md").write_text("## 第二节：月光\n\n月光蛊亮了。\n", encoding="utf-8")
    return tmp / "original"


def variant(tmp, name, p1, plot_sizes=()):
    root = tmp / name
    out = root / "translation" / "ru" / "volume 1"
    out.mkdir(parents=True)
    (out / "1.md").write_text(f"## Глава 1. Цикада\n\n{p1}[^1]\n\nЦикада улетела.\n\n[^1]: Сноска.\n", encoding="utf-8")
    (out / "2.md").write_text("## Глава 2. Лунный свет\n\nГу лунного света засиял.\n", encoding="utf-8")
    (root / "termbase.txt").write_text("方源 | Фан Юань | персонаж\n春秋蝉 | Цикада весны и осени | гу | | | | | core\n"
                                       "月光蛊 | гу лунного света | гу\n", encoding="utf-8")
    (root / "flags.jsonl").write_text(json.dumps({"chapter": 1, "check": "term_missing", "n": 2,
                                                  "excerpt": "春秋蝉 — Цикада весны и осени"}, ensure_ascii=False)
                                      + "\n" + json.dumps({"chapter": 1, "check": "footnotes_many", "n": None,
                                                           "excerpt": "x"}) + "\n", encoding="utf-8")
    (root / "pipeline.toml").write_text("limit_threshold = 80\nplot_limit_tokens = 1500\n", encoding="utf-8")
    rec = lambda ts, extra, week, step="translator": json.dumps(
        {"ts": ts, **extra, "step": step, "input_tokens": 1000, "cached_input_tokens": 0, "output_tokens": 300,
         "reasoning_output_tokens": 100, "duration_s": 60, "usedPercent": {"5h": week * 2, "week": week}})
    (root / "usage.jsonl").write_text("\n".join([
        rec("2026-12-01T10:00:00+00:00", {"batch": [1, 2]}, 10),
        rec("2026-12-01T10:01:30+00:00", {"chapter": 1}, 12, "pravka"),
        rec("2026-12-01T10:02:00+00:00", {"probe": True, "chapter": 1}, 13),
        rec("2026-12-01T10:03:00+00:00", {"batch": [1, 2]}, 13, "chronicler"),
    ]) + "\n", encoding="utf-8")
    git = lambda *a: subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True)
    git("init", "-q")
    git("config", "user.email", "t@t")
    git("config", "user.name", "t")
    for i, size in enumerate(plot_sizes, 1):
        (root / "card-plot.txt").write_text("я" * (3 * size), encoding="utf-8")
        git("add", "card-plot.txt")
        git("commit", "-q", "-m", f"translate: volume 1, glavy {i}-{i} (#{i}-{i})")
    return root


def report(out, label, extra_items=(), flag="настоящий", read1="3 из 3"):
    (out / f"report-{label}.md").write_text(
        f"## Глава 0001\nПрочитано абзацев: {read1}\n" + "".join(f"{x}\n" for x in extra_items)
        + f"- флаг 1: {flag} | перевод пропустил термин\n\n## Глава 0002\nПрочитано абзацев: 1 из 1\n",
        encoding="utf-8")


def setup(tmp):
    orig = original(tmp)
    a = variant(tmp, "a", "Фан Юань улыбнулся.", plot_sizes=(100, 400))
    b = variant(tmp, "b", "Фан улыбнулась.")
    out = tmp / "eval"
    assert cli.main(["pilot-pack", str(a), str(b), "--chapters", "1-2", "--original", str(orig),
                     "--out", str(out)]) == 0
    return out


def test_pack_pairs_paragraphs_and_hides_the_recipe(tmp_path):
    out = setup(tmp_path)
    text = (out / "A" / "0001.md").read_text(encoding="utf-8")
    assert 'paragraphs="2"' in text
    assert '<p n="1">\n<original>方源笑了。</original>\n<translation>Фан Юань улыбнулся.[^1]</translation>' in text
    assert "方源 — Фан Юань — персонаж" in text and "春秋蝉 — Цикада весны и осени" in text  # core found in глава
    assert "月光蛊" not in text  # not in this глава
    assert '<flag id="1" n="2" check="term_missing">' in text and "footnotes_many" not in text
    assert "<notes>\n[^1]: Сноска.\n</notes>" in text
    assert "a" not in {p.name for p in (out / "A").iterdir()}


def test_expense_shares_by_hanzi_and_skips_probes(tmp_path):
    out = setup(tmp_path)
    exp = (out / pilot.EXPENSE_FILE).read_text(encoding="utf-8")
    a = exp.split("## Вариант B")[0]
    # translator delta 2% over 1+2 by hanzi (12 and 7, titles included), pravka 1% (up to the probe record)
    # on 1, probe skipped, chronicler is last: unknown
    assert "| 0001 | 12 | 3 | 2 263 |" in a and "| 2.26 | 4.53 |" in a
    assert "| всего | 19 | 3 |" in a and "| 3.00 | 6.00 |" in a
    assert "Вызовов без замера % (1)" in a
    assert "| 0001 | 100 |" in a and "| 0002 | 400 |" in a
    assert "Нет данных: нет коммитов" in exp.split("## Вариант B")[1]


def test_merge_checks_completeness(tmp_path, capsys):
    out = setup(tmp_path)
    report(out, "A", read1="2 из 3")
    assert cli.main(["pilot-merge", "--out", str(out)]) == 1
    msg = capsys.readouterr().out
    assert "needs `Прочитано абзацев: 2 из 2`" in msg and "no report" in msg


def test_merge_lists_diverging_paragraphs(tmp_path):
    out = setup(tmp_path)
    report(out, "A", read1="2 из 2")
    report(out, "B", ["- [1] род и обращения | «Фан улыбнулась» | Фан Юань — мужчина"], flag="ложный",
           read1="2 из 2")
    assert cli.main(["pilot-merge", "--out", str(out)]) == 0
    m = (out / pilot.MERGED_FILE).read_text(encoding="utf-8")
    assert "| 0001 | 0 / 0 | 0 / 1 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 0 | 0 / 1 |" in m
    assert "### Глава 0001, абзац [1]" in m
    assert "**A:** Фан Юань улыбнулся.[^1]\n- ошибок нет" in m
    assert "**B:** Фан улыбнулась.[^1]\n- род и обращения: «Фан улыбнулась» | Фан Юань — мужчина" in m
    assert "# Расход и сюжет карточки" in m
