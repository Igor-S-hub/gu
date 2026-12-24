import json
from pathlib import Path

import subprocess

import pytest

from gu_pipeline import engine, prompt, runner
from gu_pipeline.config import Config, Step
from gu_pipeline.corpus import Chapter


def chapters():
    return [Chapter(1, n, n, f"标题{n}", ["甲。", "乙。"], 100) for n in (1, 2, 3)] + \
           [Chapter(2, 1, 4, "标题", ["丙。"], 100)]


def win(used, resets=1000.0):
    return engine.Window(used, resets)


class FakeTime:
    """Wall clock that advances by each sleep."""

    def __init__(self, now=0.0):
        self.now, self.sleeps = now, []

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s

    def clock(self):
        return self.now


class Reads:
    """Limits reader answering from a list, one answer per read; records (engine, mode) of every read."""

    def __init__(self, *answers):
        self.answers, self.seen = list(answers), []

    def __call__(self, engine_name, mode):
        self.seen.append((engine_name, mode))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


def ok(used=1, week=1):
    return engine.Limits(win(used), win(week))


@pytest.fixture(autouse=True)
def no_real_agent(monkeypatch):
    monkeypatch.setattr(engine, "read_limits", lambda eng, mode: engine.Limits(win(1), win(1)))


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "role.md").write_text("role")
    (tmp_path / "style.md").write_text("STYLE-TEXT")
    git = lambda *a: subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    git("add", ".")
    git("commit", "-qm", "init")
    cfg = Config(250, tmp_path / "style.md", {"translator": Step("codex", "m", "medium", tmp_path / "role.md")}, term_check=False, limit=80, limit_week=80)
    return tmp_path, cfg


def good_answer(chs):
    return "".join(
        f'<chapter id="{c.global_number:04d}">\n<title>Заголовок {c.number}</title>\n'
        + "".join(f"[{i}] Абзац {i}.\n" for i in range(1, len(c.paragraphs) + 1)) + "</chapter>\n"
        for c in chs)


def fake(answers, seen):
    def call(inv, usage_path, extra=None):
        seen.append(inv)
        text = answers.pop(0)
        return engine.Result(text, "sid-1", engine.Tokens(10, 0, 5, 1), 0, 1.5)
    return call


def commits(root):
    return subprocess.run(["git", "log", "--format=%s"], cwd=root, capture_output=True, text=True).stdout.split("\n")[:-1]


def test_prompt_has_style_first_then_mirror():
    msg = prompt.translator("STYLE", chapters()[:1])
    assert msg.startswith("STYLE") and msg.index('<chapter id="0001">') > len("STYLE")


def test_batch_is_translated_written_and_committed_once(repo, capsys):
    root, cfg = repo
    seen = []
    chs = chapters()
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], seen), limit_chapters=2)
    assert (root / "translation/ru/volume 1/1.md").read_text() == "## Глава 1. Заголовок 1\n\nАбзац 1.\n\nАбзац 2.\n"
    assert (root / "translation/ru/volume 1/2.md").exists()
    assert len(commits(root)) == 2 and "volume 1" in commits(root)[0]
    assert len(seen) == 1 and seen[0].stdin.startswith("STYLE-TEXT")
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("Пачка") and out[1].startswith("    translator") and "sid-1" in out[1]
    assert any(ln.startswith("Глава") for ln in out)


def test_resume_starts_at_first_untranslated(repo):
    root, cfg = repo
    chs = chapters()
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=2)
    seen = []
    runner.run(cfg, chs, root, call=fake([good_answer(chs[2:3])], seen), limit_chapters=1)
    assert '<chapter id="0003">' in seen[0].stdin and '<chapter id="0001">' not in seen[0].stdin


def test_hard_failure_stops_and_leaves_nothing(repo):
    root, cfg = repo
    chs = chapters()
    bad = good_answer(chs[:2]).replace("Абзац 2.", "Абзац 蛊.", 1)
    with pytest.raises(runner.HardStop) as e:
        runner.run(cfg, chs, root, call=fake([bad], []), limit_chapters=2)
    assert "cjk_in_paragraph" in str(e.value) and "sid-1" in str(e.value)
    assert commits(root) == ["init"]
    assert not (root / "translation").exists()


def test_engine_failure_is_a_hard_stop(repo):
    root, cfg = repo
    def call(inv, usage_path, extra=None):
        return engine.Result(None, "sid-9", engine.Tokens(), 1, 0.1, engine.Failure("other", "boom"))
    with pytest.raises(runner.HardStop, match="boom"):
        runner.run(cfg, chapters(), root, call=call, limit_chapters=1)
    assert commits(root) == ["init"]


def test_failed_commit_leaves_no_files_and_nothing_staged(repo):
    root, cfg = repo
    hook = root / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    chs = chapters()
    with pytest.raises(runner.HardStop, match="commit"):
        runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=2)
    assert not list((root / "translation").rglob("*.md"))
    status = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True).stdout
    assert "translation" not in status and ".pipeline-tmp" not in status
    assert commits(root) == ["init"]


def test_startup_discards_uncommitted_translation_drafts_and_says_so(repo, capsys):
    root, cfg = repo
    chs = chapters()
    stray = root / "translation/ru/volume 1/1.md"
    stray.parent.mkdir(parents=True)
    stray.write_text("half written")
    (root / "notes.txt").write_text("not pipeline-owned")
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1)
    out = capsys.readouterr().out
    assert "discarded" in out and "translation/ru/volume 1/1.md" in out
    assert "Абзац 1." in stray.read_text()
    assert (root / "notes.txt").read_text() == "not pipeline-owned"


def test_startup_refuses_on_uncommitted_termbase_and_keeps_the_edit(repo):
    root, cfg = repo
    (root / "termbase.txt").write_text("春秋蝉 | Цикада | гу\n")
    seen = []
    with pytest.raises(runner.HardStop, match="commit or revert"):
        runner.run(cfg, chapters(), root, call=fake([], seen), limit_chapters=1)
    assert seen == [] and (root / "termbase.txt").read_text() == "春秋蝉 | Цикада | гу\n"


def test_startup_restores_modified_committed_files(repo):
    root, cfg = repo
    chs = chapters()
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=2)
    done = root / "translation/ru/volume 1/1.md"
    good = done.read_text()
    done.write_text("hand scribble")
    runner.run(cfg, chs, root, call=fake([good_answer(chs[2:3])], []), limit_chapters=1)
    assert done.read_text() == good


def test_tail_of_previous_chapter_comes_from_committed_file_across_batches(repo):
    root, cfg = repo
    chs = chapters()
    seen = []
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2]), good_answer(chs[2:3])], seen), limit_chapters=3)
    assert "<previous_chapter>" not in seen[0].stdin  # first глава of the novel: no tail
    second = seen[1].stdin
    assert "<previous_chapter>" in second and "乙。" in second and "Абзац 2." in second
    assert second.index("<previous_chapter>") < second.index('<chapter id="0003">')
    assert second.index("STYLE-TEXT") < second.index("<previous_chapter>")


def test_tail_keeps_only_last_two_paragraphs_and_no_footnotes(tmp_path):
    prev = Chapter(1, 1, 1, "t", ["a。", "b。", "c。"], 1)
    tr = "## Глава 1. Т\n\nОдин.\n\nДва[^1].\n\nТри.\n\n[^1]: Сноска.\n"
    msg = prompt.translator("S", chapters()[1:2], previous=(prev, tr))
    assert "[^" not in msg
    assert "b。\nc。" in msg and "a。" not in msg
    assert "Два." in msg and "Три." in msg and "Один." not in msg and "Сноска" not in msg


def test_run_stops_after_requested_range_with_everything_committed(repo):
    root, cfg = repo
    chs = chapters()
    seen = []
    n = runner.run(cfg, chs, root, call=fake([good_answer(chs[1:3])], seen), first=2, last=3)
    assert n == 2 and len(seen) == 1
    assert '<chapter id="0001">' not in seen[0].stdin and '<chapter id="0004">' not in seen[0].stdin
    assert not (root / "translation/ru/volume 1/1.md").exists()
    assert (root / "translation/ru/volume 1/3.md").exists() and not (root / "translation/ru/volume 2/1.md").exists()
    assert subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True).stdout == ""


def test_missing_previous_translation_warns_and_goes_without_tail(repo, capsys):
    root, cfg = repo
    chs = chapters()
    seen = []
    runner.run(cfg, chs, root, call=fake([good_answer(chs[1:2])], seen), first=2, last=2)
    assert "<previous_chapter>" not in seen[0].stdin
    assert "WARNING" in capsys.readouterr().out


def read_flags(root):
    import json
    return [json.loads(ln) for ln in (root / "flags.jsonl").read_text(encoding="utf-8").splitlines()]


def test_hard_check_failure_appends_flags_jsonl_per_finding_and_prints(repo, capsys):
    root, cfg = repo
    chs = chapters()
    bad = good_answer(chs[:2]).replace("Абзац 2.", "Абзац 蛊.", 1)
    with pytest.raises(runner.HardStop):
        runner.run(cfg, chs, root, call=fake([bad], []), limit_chapters=2)
    [rec] = read_flags(root)
    assert rec["chapter"] == 1 and rec["check"] == "cjk_in_paragraph" and rec["n"] == 2
    assert "蛊" in rec["excerpt"] and rec["session_id"] == "sid-1"
    assert "cjk_in_paragraph" in capsys.readouterr().out
    assert not (root / "failures.jsonl").exists()


def test_flags_jsonl_for_chapter_level_and_engine_failures(repo):
    root, cfg = repo
    chs = chapters()
    with pytest.raises(runner.HardStop):
        runner.run(cfg, chs, root, call=fake([good_answer(chs[:1])], []), limit_chapters=2)
    [rec] = read_flags(root)
    assert rec["chapter"] == 2 and rec["check"] == "chapter_missing" and rec["n"] is None

    def call(inv, usage_path, extra=None):
        return engine.Result(None, "sid-9", engine.Tokens(), 1, 0.1, engine.Failure("other", "boom"))
    with pytest.raises(runner.HardStop):
        runner.run(cfg, chs, root, call=call, limit_chapters=1)
    last = read_flags(root)[-1]
    assert last["check"] == "engine_other" and "boom" in last["excerpt"] and last["session_id"] == "sid-9"
    assert last["chapter"] == 1


def net_fail():
    return engine.Result(None, "sid-n", engine.Tokens(), 1, 0.1, engine.Failure("network", "stream disconnected"))


def test_network_errors_retry_without_cap_with_backoff_and_progress_every_5_minutes(repo, capsys):
    root, cfg = repo
    chs = chapters()
    ok = engine.Result(good_answer(chs[:2]), "sid-1", engine.Tokens(10, 0, 5, 1), 0, 1.5)
    results = [net_fail() for _ in range(40)] + [ok]
    calls, sleeps = [], []

    def call(inv, usage_path, extra=None):
        calls.append(1)
        return results.pop(0)

    n = runner.run(cfg, chs, root, call=call, limit_chapters=1, sleep=sleeps.append)
    assert n == 2 and len(calls) == 41 and (root / "translation/ru/volume 1/1.md").exists()
    assert sleeps[0] < sleeps[1] <= max(sleeps)  # backoff grows, then levels off
    assert sum(sleeps) >= 40 * 5
    lines = [ln for ln in capsys.readouterr().out.splitlines() if "total_wait_time" in ln]
    assert lines[0] == "00:05 total_wait_time" and lines[1] == "00:10 total_wait_time"
    assert len(lines) == int(sum(sleeps) // 300)


def test_killed_mid_batch_leaves_committed_untouched_and_restart_redoes_batch(repo):
    root, cfg = repo
    chs = chapters()
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=2)
    head = commits(root)

    def killed(inv, usage_path, extra=None):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        runner.run(cfg, chs, root, call=killed, limit_chapters=1)
    assert commits(root) == head and not (root / "translation/ru/volume 1/3.md").exists()
    seen = []
    runner.run(cfg, chs, root, call=fake([good_answer(chs[2:3])], seen), limit_chapters=1)
    assert '<chapter id="0003">' in seen[0].stdin and (root / "translation/ru/volume 1/3.md").exists()
    assert not list(root.glob(".pipeline-tmp-*")) and not (root / "state.json").exists()


def test_usage_jsonl_records_used_percent_of_both_windows(repo):
    import json
    root, cfg = repo
    chs = chapters()
    seen_extra = []

    def call(inv, usage_path, extra=None):
        seen_extra.append(extra)
        return engine.Result(good_answer(chs[:2]), "s", engine.Tokens(), 0, 1)
    runner.run(cfg, chs, root, call=call, limit_chapters=1,
               limits=lambda eng, mode: engine.Limits(win(12.5), win(34)))
    assert seen_extra[0]["usedPercent"] == {"5h": 12.5, "week": 34}
    p = root / "u.jsonl"
    inv = engine.build_invocation("translator", root / "role.md", "m", "medium", "x", engine="codex")
    engine.append_usage(p, inv, engine.Result("t", "s", engine.Tokens(), 0, 1), seen_extra[0])
    assert json.loads(p.read_text())["usedPercent"] == {"5h": 12.5, "week": 34}


def test_usage_limit_in_a_later_step_discards_the_whole_pachka_and_redoes_it_from_the_translator(repo):
    root, cfg = repo
    chs = chapters()
    shrink = Step("codex", "m3", "low", root / "role.md")
    cfg = Config(250, cfg.style, {**cfg.steps, "chronicler": Step("codex", "m2", "low", root / "role.md"), "plot_shrink": shrink},
                 term_check=False, limit=80, limit_week=80)
    limit_err = engine.Result(None, "s", engine.Tokens(), 1, 0.1, engine.Failure("usage_limit", "usage limit"))
    card_ok = "<plot>\nX\n</plot>\n<characters>\n</characters>\n"
    answers = [good_answer(chs[:2]), limit_err, good_answer(chs[:2]), card_ok]
    seen = []

    def call(inv, usage_path, extra=None):
        seen.append(inv.step)
        a = answers.pop(0)
        return a if isinstance(a, engine.Result) else engine.Result(a, "s", engine.Tokens(), 0, 1)
    t = FakeTime()
    runner.run(cfg, chs, root, call=call, limit_chapters=1, sleep=t.sleep, clock=t.clock)
    assert seen == ["translator", "chronicler", "translator", "chronicler"] and t.sleeps
    assert len(commits(root)) == 2


def test_dry_run_prints_translator_and_the_argv_of_later_steps(repo, capsys):
    root, cfg = repo
    cfg = Config(250, cfg.style, {**cfg.steps, "chronicler": Step("codex", "m2", "low", root / "role.md"),
                                  "plot_shrink": Step("codex", "m3", "low", root / "role.md")}, term_check=False, limit=80, limit_week=80)
    runner.run(cfg, chapters(), root, call=fake([], []), limit_chapters=1, dry_run=True)
    out = capsys.readouterr().out
    assert "-m m " in out and "then chronicler" in out and "-m m2 " in out and "then plot_shrink" in out
    assert commits(root) == ["init"]


def test_main_reports_a_stop_raised_outside_a_step(monkeypatch, capsys):
    from gu_pipeline import __main__ as cli

    def boom(*a, **k):
        raise runner.HardStop("card: bad row")
    monkeypatch.setattr(cli.runner, "run", boom)
    monkeypatch.setattr(cli.config, "load", lambda p: None)
    monkeypatch.setattr(cli.corpus, "load", lambda p: [])
    assert cli.main(["run"]) == 1
    assert "СТОП: card: bad row" in capsys.readouterr().out


def test_gate_under_both_windows_goes_without_a_nap(repo):
    root, cfg = repo
    chs = chapters()
    reads, sleeps = Reads(ok(79.9, 79.9)), []
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1, sleep=sleeps.append, limits=reads)
    assert sleeps == [] and reads.seen == [("codex", "before_call")]


@pytest.mark.parametrize("over", [engine.Limits(win(80, 5000), win(1)), engine.Limits(win(1), win(80, 9000))])
def test_gate_over_either_window_naps_five_minutes_and_rechecks_in_waiting_mode(repo, capsys, over):
    root, cfg = repo
    chs = chapters()
    t, reads = FakeTime(4000.0), Reads(over, over, ok())
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1,
               sleep=t.sleep, clock=t.clock, limits=reads)
    assert t.sleeps == [300, 300] and reads.answers == []
    assert reads.seen == [("codex", "before_call"), ("codex", "waiting"), ("codex", "waiting")]
    out = capsys.readouterr().out
    assert out.count("ЛИМИТ") == 2 and "80%" in out and "5 мин" in out


def test_gate_thresholds_are_per_window(repo):
    root, cfg = repo
    cfg = Config(cfg.batch_hanzi, cfg.style, cfg.steps, limit=97, term_check=False, limit_week=99.9)
    chs = chapters()
    sleeps = []
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1,
               sleep=sleeps.append, limits=Reads(engine.Limits(win(96.9), win(99))))
    assert sleeps == []
    t = FakeTime()
    runner.run(cfg, chs, root, call=fake([good_answer(chs[2:3])], []), limit_chapters=1, sleep=t.sleep,
               clock=t.clock, limits=Reads(engine.Limits(win(97), win(10)), ok()))
    assert t.sleeps == [300]


def test_gate_unknown_limits_try_the_call_without_waiting(repo, capsys):
    root, cfg = repo
    chs = chapters()
    t, reads = FakeTime(), Reads(None)
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1,
               sleep=t.sleep, clock=t.clock, limits=reads)
    assert t.sleeps == [] and [m for _, m in reads.seen] == ["before_call"]
    assert "ЛИМИТ" not in capsys.readouterr().out


def test_gate_window_whose_reset_time_has_passed_counts_as_reset(repo):
    root, cfg = repo
    chs = chapters()
    t = FakeTime(now=2000.0)
    reads = Reads(engine.Limits(win(99, resets=1500.0), win(10)))      # over the threshold, but already reset
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1, sleep=t.sleep,
               clock=t.clock, limits=reads)
    assert t.sleeps == []


def test_gate_window_not_yet_reset_still_waits(repo):
    root, cfg = repo
    chs = chapters()
    t = FakeTime(now=2000.0)
    reads = Reads(engine.Limits(win(99, resets=2100.0), win(10)), ok())
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1, sleep=t.sleep,
               clock=t.clock, limits=reads)
    assert t.sleeps == [300]


def test_ledger_line_marks_a_stale_value_with_the_reason(capsys):
    from gu_pipeline import ledger
    lim = engine.Limits(win(73, resets=1797627000.0), win(10), stale="/usage: timeout")
    ledger.limit_wait_line("claude", lim, lim.windows()[:1], 300)
    out = capsys.readouterr().out
    assert "окно 5h 73%" in out and "(устарело, /usage: timeout)" in out and out.rstrip().endswith("ждём 5 мин")


def test_gate_nap_is_measured_against_the_wall_clock(repo):
    root, cfg = repo
    chs = chapters()
    t = FakeTime()

    def sleep(s):
        t.sleep(s)
        if len(t.sleeps) == 1:
            t.now += 20000  # suspended during the first nap
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1,
               sleep=sleep, clock=t.clock, limits=Reads(engine.Limits(win(99), win(1)), ok()))
    assert t.sleeps == [300]


def test_gate_nap_continues_when_a_sleep_returns_early(repo):
    root, cfg = repo
    chs = chapters()
    t = FakeTime()
    sleep = lambda s: t.sleep(s / 2)  # a sleep cut short
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1,
               sleep=sleep, clock=t.clock, limits=Reads(engine.Limits(win(99), win(1)), ok()))
    assert t.now == 300 and len(t.sleeps) > 1


def test_gate_uses_the_engine_of_the_step(repo, monkeypatch):
    from gu_pipeline.engine import _codex, core
    monkeypatch.setitem(core._MODULES, "other", _codex)
    root, cfg = repo
    cfg = Config(cfg.batch_hanzi, cfg.style, {"translator": Step("other", "m", "medium", root / "role.md")},
                 term_check=False, limit=80, limit_week=80)
    chs = chapters()
    t, reads = FakeTime(), Reads(engine.Limits(win(99), win(1)), ok())
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1,
               sleep=t.sleep, clock=t.clock, limits=reads)
    assert reads.seen == [("other", "before_call"), ("other", "waiting")]


def test_unreadable_limits_are_unknown_and_the_call_is_tried(repo, capsys):
    root, cfg = repo
    chs = chapters()
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1,
               limits=Reads(engine.LimitReadError("bad payload")))
    assert "не прочитан (bad payload), пробуем вызов" in capsys.readouterr().out


def test_unreadable_limits_while_waiting_end_the_wait_and_try(repo):
    root, cfg = repo
    chs = chapters()
    t = FakeTime()
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1,
               sleep=t.sleep, clock=t.clock, limits=Reads(engine.Limits(win(99), win(1)), engine.LimitReadError("bad payload")))
    assert t.sleeps == [300]


def test_unknown_limits_while_waiting_end_the_wait_and_try(repo):
    root, cfg = repo
    chs = chapters()
    t = FakeTime()
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1,
               sleep=t.sleep, clock=t.clock, limits=Reads(engine.Limits(win(99), win(1)), None, ok()))
    assert t.sleeps == [300]


def test_usage_limit_error_discards_the_unit_naps_and_runs_the_same_loop(repo, capsys):
    root, cfg = repo
    chs = chapters()
    err = engine.Result("ignored", "s", engine.Tokens(), 1, 0.1, engine.Failure("usage_limit", "usage limit"))
    answers, seen = [err, engine.Result(good_answer(chs[:2]), "s2", engine.Tokens(), 0, 1)], []

    def call(inv, usage_path, extra=None):
        seen.append(inv)
        return answers.pop(0)

    over = engine.Limits(win(100, 3000), win(10))
    # before call 1: ok; after the refusal: over, over, ok (waiting); before call 2: ok
    reads, t = Reads(ok(), over, over, ok(), ok()), FakeTime(1000.0)
    runner.run(cfg, chs, root, call=call, limit_chapters=1, sleep=t.sleep, clock=t.clock, limits=reads)
    assert len(seen) == 2 and seen[0].stdin == seen[1].stdin
    assert t.sleeps == [300, 300] and reads.answers == []
    assert [m for _, m in reads.seen] == ["before_call", "waiting", "waiting", "waiting", "before_call"]
    assert "unit discarded" in capsys.readouterr().out
    assert len(commits(root)) == 2 and (root / "translation/ru/volume 1/1.md").exists()


def test_after_a_refusal_with_limits_under_the_thresholds_it_still_naps_once(repo):
    root, cfg = repo
    chs = chapters()
    err = engine.Result(None, "s", engine.Tokens(), 1, 0.1, engine.Failure("usage_limit", "usage limit"))
    answers = [err, engine.Result(good_answer(chs[:2]), "s2", engine.Tokens(), 0, 1)]
    t = FakeTime()
    runner.run(cfg, chs, root, call=lambda inv, u, extra=None: answers.pop(0), limit_chapters=1,
               sleep=t.sleep, clock=t.clock, limits=Reads(ok(), ok(), ok(), ok()))
    assert t.sleeps == [300]


def test_after_a_refusal_unknown_limits_nap_once_then_try(repo):
    root, cfg = repo
    chs = chapters()
    err = engine.Result(None, "s", engine.Tokens(), 1, 0.1, engine.Failure("usage_limit", "usage limit"))
    answers = [err, engine.Result(good_answer(chs[:2]), "s2", engine.Tokens(), 0, 1)]
    t = FakeTime()
    runner.run(cfg, chs, root, call=lambda inv, u, extra=None: answers.pop(0), limit_chapters=1,
               sleep=t.sleep, clock=t.clock, limits=Reads(ok(), None, None, ok()))
    assert t.sleeps == [300]


# --- a Claude step end-to-end through the gate, with a fake Claude CLI -------------------------------------------

REAL_READ_LIMITS = engine.read_limits
CLAUDE_FIX = Path(__file__).parent / "fixtures" / "claude"


class FakeClaudeCli:
    """Fake `claude` binary behind subprocess.run: `/usage` answers from `usages` in turn, a call answers `answers`."""

    def __init__(self, monkeypatch, usages, answers):
        self.usages, self.answers, self.asked = list(usages), list(answers), []

        real_run = subprocess.run

        def run(argv, **kw):
            if argv[0] != "claude":  # git and the like
                return real_run(argv, **kw)
            if "/usage" in argv:
                self.asked.append("usage")
                return subprocess.CompletedProcess(argv, 0, self.usages.pop(0), "")
            self.asked.append("call")
            return subprocess.CompletedProcess(argv, 0, self.answers.pop(0), "")

        monkeypatch.setattr(subprocess, "run", run)


def claude_stream(text):
    evs = [json.loads(l) for l in (CLAUDE_FIX / "stream_ok.jsonl").read_text(encoding="utf-8").splitlines()]
    for e in evs:
        if e["type"] == "result":
            e["result"] = text
    return "".join(json.dumps(e) + "\n" for e in evs)


@pytest.fixture
def claude_repo(repo, monkeypatch):
    from gu_pipeline.engine import _claude
    _claude.forget_limits()
    monkeypatch.setattr(engine, "read_limits", REAL_READ_LIMITS)
    root, cfg = repo
    cfg = Config(cfg.batch_hanzi, cfg.style, {"translator": Step("claude", "m", "medium", root / "role.md")},
                 term_check=False, limit=80, limit_week=80)
    yield root, cfg
    _claude.forget_limits()


def test_claude_step_runs_through_the_gate_asking_usage_once_then_using_the_events(claude_repo, monkeypatch):
    root, cfg = claude_repo
    chs = chapters()
    usage = (CLAUDE_FIX / "usage_ok.jsonl").read_text(encoding="utf-8")
    cli = FakeClaudeCli(monkeypatch, [usage], [claude_stream(good_answer(chs[:2])), claude_stream(good_answer(chs[2:3]))])
    t = FakeTime()
    runner.run(cfg, chs, root, limit_chapters=3, sleep=t.sleep, clock=t.clock)
    assert cli.asked == ["usage", "call", "call"] and t.sleeps == []
    assert (root / "translation/ru/volume 1/1.md").exists() and (root / "translation/ru/volume 1/3.md").exists()


def test_claude_step_with_unknown_usage_tries_the_call_without_waiting(claude_repo, monkeypatch):
    from gu_pipeline.engine import _claude
    root, cfg = claude_repo
    chs = chapters()
    cli = FakeClaudeCli(monkeypatch, [(CLAUDE_FIX / "usage_null.jsonl").read_text(encoding="utf-8")],
                        [claude_stream(good_answer(chs[:2]))])
    t = FakeTime()
    monkeypatch.setattr(_claude, "_now", t.clock)
    runner.run(cfg, chs, root, limit_chapters=1, sleep=t.sleep, clock=t.clock)
    assert cli.asked == ["usage", "call"] and t.sleeps == []


def test_claude_usage_limit_refusal_waits_and_restarts_without_a_redundant_usage_request(claude_repo, monkeypatch):
    root, cfg = claude_repo
    chs = chapters()
    refused = claude_stream("You've hit your session limit · resets 3pm").replace('"is_error": false', '"is_error": true')
    cli = FakeClaudeCli(monkeypatch, [(CLAUDE_FIX / "usage_ok.jsonl").read_text(encoding="utf-8")],
                        [refused, claude_stream(good_answer(chs[:2]))])
    t = FakeTime()
    runner.run(cfg, chs, root, limit_chapters=1, sleep=t.sleep, clock=t.clock)
    assert cli.asked == ["usage", "call", "call"] and t.sleeps == [300]


# --- limit marking after a refusal, and thresholds re-read from pipeline.toml ------------------------------------

def write_toml(root, limit=100, week=100, extra="", engine_name="codex"):
    (root / "pipeline.toml").write_text(
        f'batch_hanzi = 250\nstyle = "style.md"\nlimit = {limit}\nlimit_week = {week}\nterm_check = false\n'
        f'card = false\narbiter = false\nnote_review = false\n{extra}[steps.translator]\nengine = "{engine_name}"\n'
        'model = "m"\neffort = "medium"\nrole_file = "role.md"\n', encoding="utf-8")
    return root / "pipeline.toml"


def sourced(root, **kw):
    from gu_pipeline import config
    return config.load(write_toml(root, **kw))


def test_refusal_marks_the_window_full_and_the_gate_waits_for_its_reset(repo, monkeypatch):
    from gu_pipeline.engine import _claude
    root, _ = repo
    cfg, chs = sourced(root, engine_name="claude"), chapters()
    t = FakeTime(1000.0)
    _claude.forget_limits()
    monkeypatch.setattr(_claude, "_now", t.clock)
    monkeypatch.setattr(_claude, "_ask_usage", lambda timeout: (_ for _ in ()).throw(engine.LimitReadError("down")))
    _claude._known.limits, _claude._known.obtained = engine.Limits(win(98, 1000.0 + 7200), win(5, 1000.0 + 90000)), 1000.0
    answers = [engine.Result(None, "s", engine.Tokens(), 1, 0.1,
                             engine.Failure("usage_limit", "You've hit your session limit · resets 3pm")),
               engine.Result(good_answer(chs[:2]), "s2", engine.Tokens(), 0, 1)]

    def call(inv, usage_path, extra=None):
        res = answers.pop(0)
        if res.failure:
            _claude._mark_full(res.failure.message)
        return res
    try:
        runner.run(cfg, chs, root, call=call, limit_chapters=1, sleep=t.sleep, clock=t.clock, limits=lambda eng, mode: _claude.read_limits(mode))
    finally:
        _claude.forget_limits()
    assert t.now >= 1000.0 + 7200 and sum(t.sleeps) == t.now - 1000.0 and len(t.sleeps) == 24   # not one nap
    assert (root / "translation/ru/volume 1/1.md").exists()


def test_thresholds_are_reread_before_a_call_and_after_each_nap(repo, capsys):
    root, _ = repo
    cfg, chs = sourced(root, limit=80), chapters()
    t = FakeTime(0.0)

    def sleep(s):
        t.sleep(s)
        if len(t.sleeps) == 2:                       # edited while the run waits
            write_toml(root, limit=95)
    reads = Reads(*[engine.Limits(win(90, 9999.0), win(1)) for _ in range(5)])
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1, sleep=sleep, clock=t.clock,
               limits=reads)
    assert t.sleeps == [300, 300]
    assert capsys.readouterr().out.count("ЛИМИТ") == 2


def test_threshold_edit_before_the_call_applies_to_that_gate(repo):
    root, _ = repo
    cfg, chs = sourced(root, limit=80), chapters()
    write_toml(root, limit=95)
    t = FakeTime()
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1, sleep=t.sleep, clock=t.clock,
               limits=Reads(engine.Limits(win(90, 9999.0), win(1))))
    assert t.sleeps == []


@pytest.mark.parametrize("broken", ["not = [toml", "limit = 'x'\n", None])
def test_a_config_that_no_longer_loads_stops_the_run(repo, broken):
    root, _ = repo
    cfg, chs = sourced(root), chapters()
    if broken is None:
        (root / "pipeline.toml").unlink()
    else:
        (root / "pipeline.toml").write_text(broken)
    with pytest.raises(runner.HardStop) as e:
        runner.run(cfg, chs, root, call=fake([], []), limit_chapters=1, sleep=lambda s: None,
                   limits=Reads(ok()))
    assert e.value.reason.startswith("pipeline.toml: ")


def test_a_config_broken_mid_wait_stops_the_run(repo):
    root, _ = repo
    cfg, chs = sourced(root, limit=80), chapters()
    t = FakeTime()

    def sleep(s):
        t.sleep(s)
        write_toml(root, limit="'x'")
    with pytest.raises(runner.HardStop, match="pipeline.toml"):
        runner.run(cfg, chs, root, call=fake([], []), limit_chapters=1, sleep=sleep, clock=t.clock,
                   limits=Reads(engine.Limits(win(90, 9999.0), win(1)), engine.Limits(win(90, 9999.0), win(1))))


def test_only_the_thresholds_are_checked_on_reread(repo):
    root, _ = repo
    cfg, chs = sourced(root), chapters()
    write_toml(root, extra="unknown_key = 1\n")   # a full config load would reject it
    t = FakeTime()
    runner.run(cfg, chs, root, call=fake([good_answer(chs[:2])], []), limit_chapters=1, sleep=t.sleep, clock=t.clock,
               limits=Reads(ok()))
    assert (root / "translation/ru/volume 1/1.md").exists()
