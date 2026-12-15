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


def test_declined_deploy_is_not_judged(tmp_path, monkeypatch):
    app = make_app(tmp_path / "app", ADAPTER.format(deploy="true", auto="false"))
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    (tmp_path / "ccloop").write_text("#!/bin/sh\n")
    (tmp_path / "ccloop").chmod(0o755)
    r, _ = runner(app, fake_session(), answer="n")
    assert r.run() == 0
    led = Ledger(app / ".ccimprove")
    assert led.cycles()[0]["status"] == "deploy-declined"
    assert led.pending() is None and led.verdict(1) is None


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
    assert Ledger(app / ".ccimprove").verdict(1)["verdicts"] == {"faults": "better"}
    assert any("judging it first" in line for line in lines)
