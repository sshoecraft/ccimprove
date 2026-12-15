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
