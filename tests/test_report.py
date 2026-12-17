from __future__ import annotations

import io
import json

from ccimprove.adapter import load
from ccimprove.report import check, load_report, main

GOOD = {"changed": True, "cause": "c", "change": "x", "files": ["src/a.py"], "tests": "ok",
        "metrics": ["errors"]}


def test_check(app):
    a = load(app)
    assert check(GOOD, a) == []
    assert check({"changed": False, "cause": "nothing proven"}, a) == []
    problems = check({"changed": True, "cause": "", "files": [], "metrics": ["nope"], "colour": 1}, a)
    text = "\n".join(problems)
    for expected in ("colour: unknown", "cause: must be non-empty", "files: must be a non-empty list",
                     "'nope' is not a metric", "change: required", "tests: required"):
        assert expected in text, expected
    assert check([], a) == ["the report must be one JSON object"]


def test_a_record_is_not_a_change(app):
    adapter = app / ".ccimprove" / "adapter.toml"
    adapter.write_text(adapter.read_text().replace('never_touch', 'records = ["reviews/**"]\nnever_touch'))
    a = load(app)
    problems = check({**GOOD, "files": ["src/a.py", "reviews/learning.jsonl"]}, a)
    assert len(problems) == 1 and "'reviews/learning.jsonl' is a record" in problems[0]
    assert check({**GOOD, "files": [str(app / "reviews" / "x.md")]}, a) != []
    assert check(GOOD, a) == []


def env(monkeypatch, app, run_id="r1"):
    monkeypatch.setenv("CCIMPROVE_ROOT", str(app))
    monkeypatch.setenv("CCIMPROVE_CYCLE", "4")
    monkeypatch.setenv("CCLOOP_RUN_ID", run_id)
    run_dir = app / ".ccloop" / "runs" / run_id
    run_dir.mkdir(parents=True)
    return run_dir


def test_accepted_report_is_stored_and_ends_the_run(app, monkeypatch, capsys):
    run_dir = env(monkeypatch, app)
    assert main(io.StringIO(json.dumps(GOOD))) == 0
    assert (run_dir / "criteria-met").read_text() == "YES\n"
    assert load_report(app, 4) == GOOD
    assert "report accepted" in capsys.readouterr().out


def test_refused_report_writes_nothing(app, monkeypatch, capsys):
    run_dir = env(monkeypatch, app)
    assert main(io.StringIO('{"changed": true}')) == 1
    assert not (run_dir / "criteria-met").exists()
    assert load_report(app, 4) is None
    assert "refused" in capsys.readouterr().err
    assert main(io.StringIO("not json")) == 1


def test_report_outside_a_cycle(monkeypatch, capsys):
    for name in ("CCIMPROVE_ROOT", "CCIMPROVE_CYCLE", "CCLOOP_RUN_ID"):
        monkeypatch.delenv(name, raising=False)
    assert main(io.StringIO(json.dumps(GOOD))) == 2
    assert "only a cycle session" in capsys.readouterr().err
