"""Pilot comparison (gu-prompts/09): pack two variants for blind оценщики, then check and merge their reports.

A variant is the root of a worktree of its branch after the run: `translation/ru/`, `termbase.txt`, `flags.jsonl`,
`usage.jsonl`, `pipeline.toml` and the git history of `card-plot.txt`. The pack shows each оценщик one variant
under a neutral label (A or B), so the recipe stays hidden; the mechanical work (paragraph pairing, counts,
expense arithmetic) is done here, the judgement by the models.
"""
from __future__ import annotations

import dataclasses
import json
import re
import subprocess
import tomllib
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import card, common, termbase
from .corpus import Chapter

LABELS = ("A", "B")
CATEGORIES = ("смысл", "род и обращения", "термин", "корявый русский", "сноска лишняя", "сноска нужна")
TERM_CHECKS = ("term_missing", "term_obsolete")
VERDICTS = ("настоящий", "ложный")
TOKENS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")
WINDOWS = ("week", "5h")
GAP_S = 600  # a usedPercent delta spanning a longer pause between calls includes foreign use: left uncounted
VARIANTS_FILE = "variants.json"
EXPENSE_FILE = "expense.md"
MERGED_FILE = "merged.md"


class PilotError(ValueError):
    pass


def parse_range(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.strip().partition("-")
        out += range(int(a), int(b or a) + 1)
    return sorted(set(out))


_NOTE = re.compile(r"\[\^\d+\]:")


def split_md(text: str) -> tuple[str, list[str], list[str]]:
    """Title, paragraphs and footnote lines of a translated глава as `mechanics.render_md` writes it."""
    parts = [p.strip() for p in text.strip().split("\n\n") if p.strip()]
    if not parts or not parts[0].startswith("## "):
        raise PilotError("no `## Глава N.` heading")
    title = re.sub(r"^## Глава \d+\.\s*", "", parts[0])
    body = parts[1:]
    return title, [p for p in body if not _NOTE.match(p)], [p for p in body if _NOTE.match(p)]


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _settings(root: Path) -> dict:
    p = root / "pipeline.toml"
    return tomllib.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


# ---------------------------------------------------------------------------------------------------- pack

def pack(chapters: list[Chapter], roots: list[Path], selected: list[int], out: Path) -> list[str]:
    by_g = {c.global_number: c for c in chapters}
    missing = [g for g in selected if g not in by_g]
    if missing:
        raise PilotError(f"no глава with global number {missing}")
    out.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    for label, root in zip(LABELS, roots):
        tb = termbase.Termbase([dataclasses.replace(e, core=False)
                                for e in termbase.Termbase.load(root / common.TERMBASE_FILE).entries])
        flags = [f for f in _jsonl(root / "flags.jsonl") if f.get("check") in TERM_CHECKS]
        (out / label).mkdir(exist_ok=True)
        for g in selected:
            ch = by_g[g]
            path = common.out_path(root, ch)
            if not path.exists():
                errors.append(f"ERROR {label}: no translation {path}")
                continue
            title, paras, notes = split_md(path.read_text(encoding="utf-8"))
            if len(paras) != len(ch.paragraphs):
                errors.append(f"ERROR {label}: глава {g:04d} has {len(paras)} paragraphs, оригинал {len(ch.paragraphs)}")
                continue
            mine = [f for f in flags if f.get("chapter") == g]
            (out / label / f"{g:04d}.md").write_text(_render(ch, title, paras, notes, tb, mine), encoding="utf-8")
    (out / VARIANTS_FILE).write_text(json.dumps(
        {"variants": {lb: str(r.resolve()) for lb, r in zip(LABELS, roots)}, "chapters": selected},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / EXPENSE_FILE).write_text(expense_report(chapters, roots, selected), encoding="utf-8")
    return errors


def _render(ch: Chapter, title: str, paras: list[str], notes: list[str], tb: termbase.Termbase,
            flags: list[dict]) -> str:
    out = [f'<chapter id="{ch.global_number:04d}" volume="{ch.volume}" number="{ch.number}" '
           f'paragraphs="{len(paras)}">']
    entries = tb.find("\n".join([ch.title, *ch.paragraphs]))  # core flags cleared by pack: entries in the глава only
    out.append("<terms>\n" + "".join(f"{e.zh} — {e.ru} — {e.type}" + (f" — {e.note}" if e.note else "") + "\n"
                                     for e in entries) + "</terms>")
    if flags:
        out.append("<flags>\n" + "".join(
            f'<flag id="{i}" n="{f.get("n") or ""}" check="{f["check"]}">{f.get("excerpt", "")}</flag>\n'
            for i, f in enumerate(flags, 1)) + "</flags>")
    out.append(f"<title>\n<original>{ch.title}</original>\n<translation>{title}</translation>\n</title>")
    for n, (zh, ru) in enumerate(zip(ch.paragraphs, paras), 1):
        out.append(f'<p n="{n}">\n<original>{zh}</original>\n<translation>{ru}</translation>\n</p>')
    if notes:
        out.append("<notes>\n" + "\n".join(notes) + "\n</notes>")
    out.append("</chapter>")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------------------------------- expense

def _ts(s: str) -> float:
    return datetime.fromisoformat(s).timestamp()


def expense(chapters: list[Chapter], root: Path, selected: list[int]) -> tuple[dict[int, dict], int, int, int]:
    """Per глава: tokens and usedPercent deltas, shared out over a пачка by hanzi. Also the number of calls, of
    calls whose delta is unknown (last call, a window reset, a long pause) and of plot_shrink calls."""
    hanzi = {c.global_number: c.hanzi for c in chapters}
    sel = set(selected)
    per = {g: {**{k: 0.0 for k in TOKENS}, **{w: 0.0 for w in WINDOWS}, "calls": 0} for g in selected}
    recs = [r for r in _jsonl(root / "usage.jsonl") if not r.get("probe")]
    calls = unknown = shrinks = 0
    for i, r in enumerate(recs):
        gs = r.get("batch") or ([r["chapter"]] if r.get("chapter") is not None else [])
        if not gs or not set(gs) <= sel:
            continue
        calls += 1
        shrinks += r.get("step") == "plot_shrink"
        nxt = recs[i + 1] if i + 1 < len(recs) else None
        delta = None
        if nxt and "usedPercent" in r and "usedPercent" in nxt and \
                _ts(nxt["ts"]) - _ts(r["ts"]) - r.get("duration_s", 0) <= GAP_S:
            d = {w: nxt["usedPercent"][w] - r["usedPercent"][w] for w in WINDOWS}
            delta = d if min(d.values()) >= 0 else None
        unknown += delta is None
        total = sum(hanzi[g] for g in gs) or 1
        for g in gs:
            share = hanzi[g] / total
            per[g]["calls"] += 1
            for k in TOKENS:
                per[g][k] += (r.get(k) or 0) * share
            for w in WINDOWS:
                per[g][w] += (delta[w] if delta else 0) * share
    return per, calls, unknown, shrinks


def plot_growth(root: Path, selected: list[int]) -> list[tuple[int, int]]:
    """(last глава of the пачка, plot size in estimated tokens) after each commit of the карточка plot."""
    log = subprocess.run(["git", "-C", str(root), "log", "--reverse", "--format=%H%x09%s", "--", card.PLOT_FILE],
                         capture_output=True, text=True)
    out = []
    for ln in log.stdout.splitlines() if log.returncode == 0 else []:
        sha, _, subject = ln.partition("\t")
        m = re.search(r"\(#\d+-(\d+)\)", subject)
        if not m or int(m.group(1)) > max(selected):
            continue
        show = subprocess.run(["git", "-C", str(root), "show", f"{sha}:{card.PLOT_FILE}"],
                              capture_output=True, text=True)
        if show.returncode == 0:
            out.append((int(m.group(1)), card.estimate_tokens(show.stdout.strip())))
    return out


def _n(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


def expense_report(chapters: list[Chapter], roots: list[Path], selected: list[int]) -> str:
    hanzi = {c.global_number: c.hanzi for c in chapters}
    novel = sum(hanzi.values())
    out = ["# Расход и сюжет карточки", ""]
    for label, root in zip(LABELS, roots):
        per, calls, unknown, shrinks = expense(chapters, root, selected)
        st = _settings(root)
        threshold = st.get("limit_threshold", 80)
        out += [f"## Вариант {label}", ""]
        if not calls:
            out += ["Нет данных: в `usage.jsonl` нет вызовов по этим главам.", ""]
        else:
            out += ["| Глава | Иероглифов | Вызовов | Вход | Кэш | Выход | Рассуждение | Неделя, % | 5 ч, % |",
                    "|---|---|---|---|---|---|---|---|---|"]
            for g in selected:
                p = per[g]
                out.append(f"| {g:04d} | {hanzi[g]} | {p['calls']} | " + " | ".join(_n(p[k]) for k in TOKENS)
                           + f" | {p['week']:.2f} | {p['5h']:.2f} |")
            h = sum(hanzi[g] for g in selected)
            tot = {k: sum(p[k] for p in per.values()) for k in (*TOKENS, *WINDOWS)}
            out.append(f"| всего | {h} | {calls} | "
                       + " | ".join(_n(tot[k]) for k in TOKENS) + f" | {tot['week']:.2f} | {tot['5h']:.2f} |")
            scale = novel / h
            week_pct, h5_pct = tot["week"] * scale, tot["5h"] * scale
            out += ["",
                    f"Экстраполяция на роман ({len(chapters)} глав, {novel} иероглифов; пересчёт по иероглифам, "
                    f"средняя глава романа {novel / len(chapters):.0f}, этих глав {h / len(selected):.0f}): "
                    f"недельного окна {week_pct:.0f}% → ≈{week_pct / threshold:.1f} нед. при паузе на {threshold}%; "
                    f"пятичасового окна {h5_pct:.0f}% → ≈{h5_pct / threshold * 5:.0f} ч. "
                    f"Срок задаёт большее из двух. Выходных токенов ≈{_n(tot['output_tokens'] * scale)}.",
                    f"Вызовов без замера % ({unknown}): последний вызов, сброс окна или пауза > {GAP_S // 60} мин; "
                    "их доля процента не учтена."]
        growth = plot_growth(root, selected)
        limit = st.get("plot_limit_tokens", 1500)
        out += ["", f"Сюжет карточки (лимит {limit} токенов, вызовов сжатия {shrinks}):", ""]
        out += ["| После главы | Токенов |", "|---|---|", *(f"| {g:04d} | {t} |" for g, t in growth)] if growth \
            else ["Нет данных: нет коммитов `card-plot.txt`."]
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------------- reports

_HEAD = re.compile(r"## Глава (\d{4})\s*$")
_READ = re.compile(r"Прочитано абзацев: (\d+) из (\d+)\s*$")
_ITEM = re.compile(r"- \[(\d+)\] ([^|]+?) \| (.+)$")
_FLAG = re.compile(r"- флаг (\d+): (\S+?) \| (.+)$")


def _packed(out: Path, label: str, g: int) -> tuple[int, int, list[str]]:
    text = (out / label / f"{g:04d}.md").read_text(encoding="utf-8")
    paras = int(re.search(r'paragraphs="(\d+)"', text).group(1))
    # translations: [0] is the title, [n] paragraph n
    return paras, len(re.findall(r"<flag id=", text)), re.findall(r"<translation>(.*?)</translation>", text, re.S)


def read_report(path: Path, out: Path, label: str, selected: list[int]) -> tuple[dict, list[str]]:
    """{глава: {"items": [(n, category, text)], "flags": {id: (verdict, text)}}} and ERROR lines."""
    errors: list[str] = []
    if not path.exists():
        return {}, [f"ERROR {label}: no report {path}"]
    rep: dict[int, dict] = {}
    cur = None
    read: dict[int, tuple[int, int]] = {}
    for ln in path.read_text(encoding="utf-8").splitlines():
        if m := _HEAD.match(ln):
            cur = int(m.group(1))
            rep[cur] = {"items": [], "flags": {}}
        elif cur is None:
            continue
        elif m := _READ.match(ln):
            read[cur] = (int(m.group(1)), int(m.group(2)))
        elif m := _FLAG.match(ln):
            rep[cur]["flags"][int(m.group(1))] = (m.group(2), m.group(3))
            if m.group(2) not in VERDICTS:
                errors.append(f"ERROR {label}: глава {cur:04d} флаг {m.group(1)}: verdict must be настоящий or ложный")
        elif m := _ITEM.match(ln):
            n, cat = int(m.group(1)), m.group(2).strip()
            rep[cur]["items"].append((n, cat, m.group(3)))
            if cat not in CATEGORIES:
                errors.append(f"ERROR {label}: глава {cur:04d} [{n}]: unknown category {cat!r}")
        elif ln.startswith("- "):
            errors.append(f"ERROR {label}: глава {cur:04d}: unparseable line {ln[:80]!r}")
    for g in selected:
        if g not in rep:
            errors.append(f"ERROR {label}: глава {g:04d} missing")
            continue
        paras, nflags, _ = _packed(out, label, g)
        if read.get(g) != (paras, paras):
            errors.append(f"ERROR {label}: глава {g:04d}: needs `Прочитано абзацев: {paras} из {paras}`")
        for n, _, _ in rep[g]["items"]:
            if not 0 <= n <= paras:
                errors.append(f"ERROR {label}: глава {g:04d}: paragraph [{n}] does not exist")
        lost = sorted(set(range(1, nflags + 1)) - set(rep[g]["flags"]))
        if lost:
            errors.append(f"ERROR {label}: глава {g:04d}: no verdict for флаг {', '.join(map(str, lost))}")
    return rep, errors


def report_path(out: Path, label: str) -> Path:
    return out / f"report-{label}.md"


def merge(out: Path) -> tuple[str, list[str]]:
    meta = json.loads((out / VARIANTS_FILE).read_text(encoding="utf-8"))
    selected = meta["chapters"]
    reps, errors = {}, []
    for label in LABELS:
        reps[label], e = read_report(report_path(out, label), out, label, selected)
        errors += e
    if errors:
        return "", errors
    lines = ["# Сравнение вариантов пилота", "",
             *(f"- {lb}: `{meta['variants'][lb]}`" for lb in LABELS), "",
             "## Ошибки по категориям (A / B)", "",
             "| Глава | " + " | ".join(CATEGORIES) + " | флаги настоящие | флаги ложные |",
             "|---" * (len(CATEGORIES) + 3) + "|"]
    tot = {lb: Counter() for lb in LABELS}
    for g in selected:
        cells = []
        cnt = {}
        for lb in LABELS:
            c = Counter(cat for _, cat, _ in reps[lb][g]["items"])
            c.update(f"флаг {v}" for v, _ in reps[lb][g]["flags"].values())
            cnt[lb] = c
            tot[lb].update(c)
        for key in (*CATEGORIES, "флаг настоящий", "флаг ложный"):
            cells.append(f"{cnt['A'][key]} / {cnt['B'][key]}")
        lines.append(f"| {g:04d} | " + " | ".join(cells) + " |")
    lines.append("| всего | " + " | ".join(f"{tot['A'][k]} / {tot['B'][k]}"
                                            for k in (*CATEGORIES, "флаг настоящий", "флаг ложный")) + " |")
    lines += ["", "## Абзацы, где варианты расходятся в ошибках", ""]
    count = 0
    for g in selected:
        texts = {lb: _packed(out, lb, g)[2] for lb in LABELS}
        by_n = {lb: {} for lb in LABELS}
        for lb in LABELS:
            for n, cat, text in reps[lb][g]["items"]:
                by_n[lb].setdefault(n, []).append((cat, text))
        for n in sorted(set(by_n["A"]) | set(by_n["B"])):
            if Counter(c for c, _ in by_n["A"].get(n, [])) == Counter(c for c, _ in by_n["B"].get(n, [])):
                continue
            count += 1
            lines += [f"### Глава {g:04d}, " + (f"абзац [{n}]" if n else "название"), ""]
            for lb in LABELS:
                lines.append(f"**{lb}:** {texts[lb][n]}")
                lines += [f"- {cat}: {text}" for cat, text in by_n[lb].get(n, [])] or ["- ошибок нет"]
                lines.append("")
    if not count:
        lines += ["Нет: в каждом абзаце у вариантов одни и те же категории ошибок.", ""]
    lines += [(out / EXPENSE_FILE).read_text(encoding="utf-8")]
    return "\n".join(lines), []
