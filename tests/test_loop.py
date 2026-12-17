"""The loop's control flow, with the cycle session replaced by a function that
does what a session would: edit a file and send a report through the real
`ccimprove report` code path. Everything else (wait, measure, test, deploy,
ledger) is the real code running real shell commands."""
from __future__ import annotations

import io
import json
import os

from ccimprove import report
from ccimprove.adapter import load
from ccimprove.ledger import Ledger
from ccimprove.loop import Runner
from ccimprove.session import Run
from conftest import make_app

ADAPTER = """
[app]
name = "toy"
test = "test -f src/fixed"

[change]
may_change = ["src/**"]

[evidence]
wait = "echo fault seen; exit 3"
ready = [3]

[[metric]]
name = "faults"
command = "if [ -f src/fixed ]; then echo '{{\\"value\\": 0, \\"n\\": 4}}'; else echo '{{\\"value\\": 3, \\"n\\": 4}}'; fi"
better = "lower"
min_n = 2

[deploy]
command = "{deploy}"
auto = {auto}
"""


def fake_session(changed=True, send=True):
    def start(adapter, cycle, since, task, **kwargs):
        assert "fault seen" in task and f"ccimprove cycle {cycle}" in task
        run_dir = adapter.root / ".ccloop" / "runs" / f"r{cycle}"
        run_dir.mkdir(parents=True)
        if changed:
            (adapter.root / "src" / "fixed").write_text("1")
        if send:
            names = ("CCIMPROVE_ROOT", "CCIMPROVE_CYCLE", "CCLOOP_RUN_ID")
            saved = {k: os.environ.get(k) for k in names}
            os.environ.update(CCIMPROVE_ROOT=str(adapter.root), CCIMPROVE_CYCLE=str(cycle),
                              CCLOOP_RUN_ID=f"r{cycle}")
            rep = {"changed": changed, "cause": "found it"}
            if changed:
                rep.update(change="made it", files=["src/fixed"], tests="ok", metrics=["faults"])
            try:
                assert report.main(io.StringIO(json.dumps(rep))) == 0
            finally:
                for k, v in saved.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
        return Run(returncode=0 if send else 1, folder=run_dir)
    return start


def runner(app, start, auto="true", deploy="true", answer="y"):
    lines = []
    r = Runner(load(app), once=True, say=lines.append, ask=lambda q: answer, start_session=start,
               interactive=True)
    return r, lines


def test_one_cycle_fixes_and_judges(tmp_path, monkeypatch):
    app = make_app(tmp_path / "app", ADAPTER.format(deploy="true", auto="true"))
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    (tmp_path / "ccloop").write_text("#!/bin/sh\n")
    (tmp_path / "ccloop").chmod(0o755)
    r, lines = runner(app, fake_session())
    assert r.run() == 0
    led = Ledger(app / ".ccimprove")
    cycle = led.cycles()[0]
    assert cycle["status"] == "awaiting-verdict" and cycle["deploy"]["status"] == "deployed"
    assert cycle["tests"]["status"] == "passed"
    assert led.verdict(1)["verdicts"] == {"faults": "better"}
    assert any("faults 3 -> 0 better" in line for line in lines)
    assert not (app / ".ccimprove" / "run.lock").exists()


def fake_ccloop(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    (tmp_path / "ccloop").write_text("#!/bin/sh\n")
    (tmp_path / "ccloop").chmod(0o755)


def test_declined_deploy_stops_the_loop_until_resolved(tmp_path, monkeypatch):
    app = make_app(tmp_path / "app", ADAPTER.format(deploy="true", auto="false"))
    fake_ccloop(tmp_path, monkeypatch)
    r, lines = runner(app, fake_session(), answer="n")
    r.once = False
    assert r.run() == 1
    led = Ledger(app / ".ccimprove")
    assert [c["status"] for c in led.cycles()] == ["deploy-declined"]
    assert led.pending() is None and led.verdict(1) is None
    assert led.unresolved()[0]["cycle"] == 1
    assert any("stopping: no cycle starts on top of an unresolved change" in line for line in lines)

    # The next run asks first; "no" starts nothing.
    r, lines = runner(app, fake_session(changed=False), answer="n")
    assert r.run() == 1
    assert len(led.cycles()) == 1 and led.unresolved()
    assert any("cycle 1 left its change unresolved" in line for line in lines)

    # "yes" is recorded, and the next cycle runs.
    r, _ = runner(app, fake_session(changed=False), answer="y")
    assert r.run() == 0
    assert [e["cycle"] for e in led.entries() if e["kind"] == "resolved"] == [1]
    assert [c["status"] for c in led.cycles()] == ["deploy-declined", "no-change"]
    assert led.unresolved() is None


def test_headless_refuses_an_unresolved_change(tmp_path, monkeypatch):
    app = make_app(tmp_path / "app", ADAPTER.format(deploy="true", auto="true"))
    fake_ccloop(tmp_path, monkeypatch)
    Ledger(app / ".ccimprove").append({"kind": "cycle", "cycle": 1, "status": "tests-failed"})
    lines = []
    r = Runner(load(app), headless=True, once=True, say=lines.append, start_session=fake_session())
    assert r.run() == 1
    assert len(Ledger(app / ".ccimprove").cycles()) == 1
    assert any("no terminal to ask on" in line for line in lines)


def test_failed_test_stops_the_loop(tmp_path, monkeypatch):
    app = make_app(tmp_path / "app", ADAPTER.format(deploy="true", auto="true").replace(
        'test = "test -f src/fixed"', 'test = "false"'))
    fake_ccloop(tmp_path, monkeypatch)
    r, _ = runner(app, fake_session())
    r.once = False
    assert r.run() == 1
    assert [c["status"] for c in Ledger(app / ".ccimprove").cycles()] == ["tests-failed"]


TWO_METRICS = ADAPTER + """
[[metric]]
name = "goals"
command = '''{goals}'''
better = "higher"
min_n = {goals_min_n}
"""


def two_metric_app(tmp_path, goals, goals_min_n=1):
    return make_app(tmp_path / "app", TWO_METRICS.format(deploy="true", auto="true", goals=goals,
                                                         goals_min_n=goals_min_n))


def test_an_unnamed_metric_that_gets_worse_regresses_the_cycle(tmp_path, monkeypatch):
    # The session names only `faults`; `goals` falls when the change is made.
    goals = ("if [ -f src/fixed ]; then echo '{\"value\": 1, \"n\": 4}'; "
             "else echo '{\"value\": 9, \"n\": 4}'; fi")
    app = two_metric_app(tmp_path, goals)
    fake_ccloop(tmp_path, monkeypatch)
    r, lines = runner(app, fake_session())
    r.once = False
    assert r.run() == 1
    led = Ledger(app / ".ccimprove")
    v = led.verdict(1)
    assert v["verdicts"] == {"faults": "better", "goals": "worse"}
    assert v["outcome"] == "regressed" and v["regressions"] == ["goals"] and v["named"] == ["faults"]
    assert led.unresolved()[0]["cycle"] == 1
    assert any("judged regressed" in line and "not named: goals 9 -> 1 worse" in line for line in lines)


def test_an_unnamed_metric_short_of_min_n_is_too_few_not_waited_on(tmp_path, monkeypatch):
    app = two_metric_app(tmp_path, "echo '{\"value\": 5, \"n\": 1}'", goals_min_n=10)
    fake_ccloop(tmp_path, monkeypatch)
    r, _ = runner(app, fake_session())
    assert r.run() == 0
    v = Ledger(app / ".ccimprove").verdict(1)
    assert v["verdicts"] == {"faults": "better", "goals": "too-few"} and v["outcome"] == "improved"


def test_files_changed_are_checked_against_the_report(tmp_path, monkeypatch):
    app = make_app(tmp_path / "app", ADAPTER.format(deploy="true", auto="true"))
    fake_ccloop(tmp_path, monkeypatch)
    (app / "src" / "owner.py").write_text("the owner's edit, made before the cycle\n")
    inner = fake_session()

    def start(adapter, cycle, since, task, **kwargs):
        (adapter.root / "src" / "extra.py").write_text("not in the report\n")
        (adapter.root / "notes.txt").write_text("outside may_change: not watched\n")
        return inner(adapter, cycle, since, task, **kwargs)

    r, lines = runner(app, start)
    assert r.run() == 0
    cycle = Ledger(app / ".ccimprove").cycles()[0]
    assert cycle["files_changed"] == ["src/extra.py", "src/fixed"]
    assert cycle["files_unreported"] == ["src/extra.py"]
    assert any("the report does not list: src/extra.py" in line for line in lines)


def test_files_changed_with_no_report_leave_the_cycle_unresolved(tmp_path, monkeypatch):
    app = make_app(tmp_path / "app", ADAPTER.format(deploy="true", auto="true"))
    fake_ccloop(tmp_path, monkeypatch)
    r, lines = runner(app, fake_session(send=False))
    assert r.run() == 1
    led = Ledger(app / ".ccimprove")
    assert led.cycles()[0]["status"] == "no-report" and led.cycles()[0]["files_changed"] == ["src/fixed"]
    assert "src/fixed" in led.unresolved()[1]


def test_records_written_in_a_no_change_cycle_leave_it_resolved(tmp_path, monkeypatch):
    # A review-only app: nothing may change, every cycle appends to its review log.
    app = make_app(tmp_path / "app", ADAPTER.format(deploy="false", auto="true").replace(
        'may_change = ["src/**"]', 'may_change = []\nrecords = ["reviews/**"]'))
    fake_ccloop(tmp_path, monkeypatch)
    (app / "reviews").mkdir()
    (app / "reviews" / "learning.jsonl").write_text('{"cycle": 0}\n')
    inner = fake_session(changed=False)
    seen = {}

    def start(adapter, cycle, since, task, **kwargs):
        seen["task"] = task
        with open(adapter.root / "reviews" / "learning.jsonl", "a") as fh:
            fh.write(f'{{"cycle": {cycle}}}\n')
        (adapter.root / "reviews" / "._learning.jsonl").write_text("AppleDouble")
        return inner(adapter, cycle, since, task, **kwargs)

    r, lines = runner(app, start)
    r.once = False
    r.max_cycles = 2
    assert r.run() == 0
    led = Ledger(app / ".ccimprove")
    assert [c["status"] for c in led.cycles()] == ["no-change", "no-change"]
    cycle = led.cycles()[0]
    assert cycle["files_changed"] == [] and cycle["files_unreported"] == []
    assert cycle["records_written"] == ["reviews/learning.jsonl"]
    assert "tests" not in cycle and "deploy" not in cycle
    assert led.unresolved() is None
    assert any("records written: reviews/learning.jsonl" in line for line in lines)
    assert "records (yours to write; not a change): reviews/**" in seen["task"]
    assert "Records it wrote: reviews/learning.jsonl" in seen["task"]


def test_records_win_where_may_change_also_matches(app):
    from ccimprove import changes
    real = os.path.realpath(app)
    actual = [os.path.join(real, "src", "a.py"), os.path.join(real, "src", "log", "x.jsonl")]
    out = changes.compare(actual, ["src/a.py"], app, ["src/log/**"])
    assert out == {"files_changed": ["src/a.py"], "files_unreported": [],
                   "records_written": ["src/log/x.jsonl"]}


def test_no_change_and_no_report(tmp_path, monkeypatch):
    app = make_app(tmp_path / "app", ADAPTER.format(deploy="true", auto="true"))
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    (tmp_path / "ccloop").write_text("#!/bin/sh\n")
    (tmp_path / "ccloop").chmod(0o755)
    r, _ = runner(app, fake_session(changed=False))
    assert r.run() == 0
    assert Ledger(app / ".ccimprove").cycles()[0]["status"] == "no-change"
    r, _ = runner(app, fake_session(send=False))
    assert r.run() == 1
    assert Ledger(app / ".ccimprove").cycles()[-1]["status"] == "no-report"


def test_app_test_output_goes_to_its_log_not_the_terminal(app, capsys):
    from ccimprove import deploy
    a = load(app)
    log = app / ".ccimprove" / "cycles" / "1" / "test.log"
    a.test = "for i in $(seq 1 300); do echo ok $i; done"
    said = []
    result = deploy.test(a, os.environ.copy(), log, say=said.append)
    assert result["status"] == "passed" and result["exit"] == 0
    assert said == [] and capsys.readouterr().out == ""
    assert log.read_text().count("\n") == 300
    a.test = "for i in $(seq 1 50); do echo line $i; done; echo boom >&2; exit 4"
    result = deploy.test(a, os.environ.copy(), log, say=said.append)
    assert result["status"] == "failed" and result["exit"] == 4
    assert "failed (exit 4" in said[0] and said[-1].strip() == "boom" and len(said) == 21
    assert capsys.readouterr().out == ""


def test_pending_change_is_judged_first(tmp_path, monkeypatch):
    app = make_app(tmp_path / "app", ADAPTER.format(deploy="true", auto="true"))
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    (tmp_path / "ccloop").write_text("#!/bin/sh\n")
    (tmp_path / "ccloop").chmod(0o755)
    (app / "src" / "fixed").write_text("1")
    Ledger(app / ".ccimprove").append({
        "kind": "cycle", "cycle": 1, "status": "awaiting-verdict",
        "before": {"faults": {"value": 3.0, "n": 4}},
        "report": {"metrics": ["faults"]}, "deploy": {"status": "deployed", "at": "2026-12-14T00:00:00+00:00"}})
    r, lines = runner(app, fake_session(changed=False))
    assert r.run() == 0
    v = Ledger(app / ".ccimprove").verdict(1)
    assert v["verdicts"] == {"faults": "better"} and v["outcome"] == "improved"
    assert any("judging it first" in line for line in lines)


def test_a_metric_that_does_not_stop_is_recorded_and_the_loop_goes_on(tmp_path, monkeypatch):
    goals = ("if [ -f src/fixed ]; then echo '{\"value\": 1, \"n\": 4}'; "
             "else echo '{\"value\": 9, \"n\": 4}'; fi")
    app = two_metric_app(tmp_path, goals)
    adapter = app / ".ccimprove" / "adapter.toml"
    adapter.write_text(adapter.read_text() + "stops = false\n")
    fake_ccloop(tmp_path, monkeypatch)
    r, lines = runner(app, fake_session())
    assert r.run() == 0
    led = Ledger(app / ".ccimprove")
    v = led.verdict(1)
    assert v["outcome"] == "regressed" and v["regressions"] == ["goals"] and v["stopping"] == []
    assert led.unresolved() is None
    assert any("stops = false" in line for line in lines)


WITHIN = """
[app]
name = "toy"

[change]
may_change = ["src/**"]

[evidence]
wait = '''{wait}'''
ready = [3]
again = [0]
verdict_within = {within}

[[metric]]
name = "slow"
command = '''{metric}'''
better = "higher"
min_n = {min_n}
"""


def pending_entry(at):
    return {"kind": "cycle", "cycle": 1, "status": "awaiting-verdict",
            "before": {"slow": {"value": 1.0, "n": 1}},
            "report": {"metrics": ["slow"]}, "deploy": {"status": "deployed", "at": at}}


def test_verdict_within_already_run_out_judges_without_waiting(tmp_path):
    app = make_app(tmp_path / "app", WITHIN.format(
        wait="touch waited; exit 3", within=1, metric="echo '{\"value\": 2, \"n\": 1}'", min_n=15))
    lines = []
    r = Runner(load(app), once=True, say=lines.append, start_session=fake_session(), interactive=True)
    result, digest = r.verify(pending_entry("2026-01-01T00:00:00+00:00"))
    assert not (app / "waited").exists() and digest is None
    v = Ledger(app / ".ccimprove").verdict(1)
    assert v["verdicts"] == {"slow": "too-few"} and v["outcome"] == "inconclusive" and v["expired"] == 1.0
    assert any("verdict_within (1h) has run out" in line for line in lines)


def test_verdict_within_runs_out_while_waiting(tmp_path):
    from ccimprove.ledger import now
    app = make_app(tmp_path / "app", WITHIN.format(
        wait="sleep 1; exit 0", within=0.0005, metric="echo '{\"value\": 2, \"n\": 1}'", min_n=15))
    r = Runner(load(app), once=True, say=lambda s: None, start_session=fake_session(), interactive=True)
    result, digest = r.verify(pending_entry(now()))
    assert result == "inconclusive" and digest is None
    assert Ledger(app / ".ccimprove").verdict(1)["expired"] == 0.0005


def test_every_digest_during_verification_reaches_the_next_cycle(tmp_path):
    wait = 'n=$(cat count 2>/dev/null || echo 0); n=$((n+1)); echo $n > count; echo "trade $n closed"; exit 3'
    metric = 'echo "{\\"value\\": 2, \\"n\\": $(cat count)}"'
    app = make_app(tmp_path / "app", WITHIN.format(wait=wait, within=24, metric=metric, min_n=3))
    from ccimprove.ledger import now
    r = Runner(load(app), once=True, say=lambda s: None, start_session=fake_session(), interactive=True)
    result, digest = r.verify(pending_entry(now()))
    assert result == "improved"
    assert digest.splitlines() == ["trade 1 closed", "", "trade 2 closed", "", "trade 3 closed"]


def test_outcome():
    from ccimprove.metrics import outcome
    assert outcome({"a": "better", "b": "worse"}, ["a"]) == "regressed"
    assert outcome({"a": "better", "b": "flat"}, ["a"]) == "improved"
    assert outcome({"a": "flat", "b": "better"}, ["a"]) == "flat"
    assert outcome({"a": "failed", "b": "flat"}, ["a"]) == "inconclusive"
    assert outcome({"a": "flat", "b": "too-few"}, ["a"]) == "flat"


def test_snapshot_sees_only_what_the_session_may_change(app):
    from ccimprove import changes
    a = load(app)
    (app / "src" / "a.py").write_text("1")
    (app / "src" / "secret.py").write_text("never_touch")
    (app / "src" / "__pycache__").mkdir()
    (app / "src" / "__pycache__" / "a.pyc").write_text("x")
    (app / "other.py").write_text("outside")
    (app / "CHANGELOG.md").write_text("log")
    before = changes.snapshot(a)
    shown = sorted(changes.shown(p, app) for p in before)
    assert shown == ["CHANGELOG.md", "src/a.py"]
    (app / "src" / "a.py").write_text("22")
    (app / "src" / "new.py").write_text("n")
    (app / "src" / "._a.py").write_text("AppleDouble: macOS metadata, not a change")
    (app / "CHANGELOG.md").unlink()
    (app / "other.py").write_text("changed, but outside")
    diff = [changes.shown(p, app) for p in changes.changed(before, changes.snapshot(a))]
    assert diff == ["CHANGELOG.md", "src/a.py", "src/new.py"]
