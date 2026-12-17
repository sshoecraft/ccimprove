from __future__ import annotations

import pytest

from ccimprove.adapter import AdapterError, find_root, load
from conftest import make_app


def test_loads_with_defaults(app):
    a = load(app)
    assert a.name == "toy"
    assert a.may_change == ["src/**", "CHANGELOG.md"]
    assert a.ready == [3] and a.again == [0]
    assert a.metrics[0].name == "errors" and a.metrics[0].min_n == 3 and a.metrics[0].timeout == 600
    assert a.deploy == "" and a.deploy_auto is False
    assert a.model == "" and a.effort == "" and a.cutoff is None


def test_session_settings_and_flags_over_them(app, monkeypatch):
    from ccimprove import cli
    adapter = app / ".ccimprove" / "adapter.toml"
    adapter.write_text(adapter.read_text() + '\n[session]\nmodel = "opus"\neffort = "high"\ncutoff = 0\n')
    a = load(app)
    assert (a.model, a.effort, a.cutoff) == ("opus", "high", 0)

    seen = {}

    class Fake:
        def __init__(self, adapter, **kw):
            seen.update(kw)

        def run(self):
            return 0

    monkeypatch.chdir(app)
    monkeypatch.setattr(cli, "Runner", Fake)
    assert cli.main(["run"]) == 0
    assert (seen["model"], seen["effort"], seen["cutoff"]) == ("opus", "high", 0)
    assert cli.main(["run", "--model", "sonnet", "--cutoff", "800"]) == 0
    assert (seen["model"], seen["effort"], seen["cutoff"]) == ("sonnet", "high", 800)


def test_stops_and_verdict_within(app):
    a = load(app)
    assert a.metrics[0].stops is True and a.verdict_within is None
    adapter = app / ".ccimprove" / "adapter.toml"
    text = adapter.read_text().replace("again = [0]", "again = [0]\nverdict_within = 2")
    adapter.write_text(text + "stops = false\n")
    a = load(app)
    assert a.metrics[0].stops is False and a.verdict_within == 2.0
    adapter.write_text(text.replace("verdict_within = 2", "verdict_within = 0"))
    with pytest.raises(AdapterError) as exc:
        load(app)
    assert "[evidence].verdict_within: must be more than 0 hours" in exc.value.problems


def test_records_and_a_review_only_scope(app):
    assert load(app).records == []
    adapter = app / ".ccimprove" / "adapter.toml"
    text = adapter.read_text().replace('may_change = ["src/**", "CHANGELOG.md"]',
                                       'may_change = []\nrecords = ["reviews/**"]')
    adapter.write_text(text)
    a = load(app)
    assert a.may_change == [] and a.records == ["reviews/**"]
    adapter.write_text(text.replace('records = ["reviews/**"]', "records = []"))
    with pytest.raises(AdapterError) as exc:
        load(app)
    assert "[change].may_change: empty, and no records; a cycle could write nothing" in exc.value.problems


def test_session_cutoff_must_not_be_negative(app):
    adapter = app / ".ccimprove" / "adapter.toml"
    adapter.write_text(adapter.read_text() + "\n[session]\ncutoff = -1\n")
    with pytest.raises(AdapterError) as exc:
        load(app)
    assert "[session].cutoff: must be 0 or more" in exc.value.problems


def test_every_problem_is_listed_at_once(tmp_path):
    root = make_app(tmp_path / "bad", """
        [app]
        prompt = 3
        colour = "red"

        [change]
        may_change = []

        [evidence]
        ready = [3]
        again = [3]

        [[metric]]
        name = "a"
        better = "sideways"
        min_n = 0

        [[metric]]
        name = "a"
        command = "x"
        better = "higher"

        [extra]
        x = 1
    """)
    with pytest.raises(AdapterError) as exc:
        load(root)
    text = "\n".join(exc.value.problems)
    for expected in ("[app].name: missing", "[app].prompt: must be str", "[app].colour: unknown field",
                     "may_change: empty", "both ready and again: [3]", "'a'.command: missing",
                     "better: must be \"higher\" or \"lower\"", "min_n: must be 1 or more",
                     "name used twice", "[extra]: unknown section"):
        assert expected in text, expected


def test_no_metric_is_a_problem(tmp_path):
    root = make_app(tmp_path / "nometric", """
        [app]
        name = "x"
        [change]
        may_change = ["**"]
    """)
    with pytest.raises(AdapterError) as exc:
        load(root)
    assert any("[[metric]]: none" in p for p in exc.value.problems)


def test_missing_adapter(tmp_path):
    with pytest.raises(AdapterError) as exc:
        load(tmp_path)
    assert "ccimprove init" in exc.value.problems[0]


def test_find_root_walks_up(app):
    deep = app / "src" / "a" / "b"
    deep.mkdir(parents=True)
    assert find_root(deep) == app.resolve()
