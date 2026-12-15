from __future__ import annotations

import pytest

from ccimprove.adapter import Metric, command_env, load
from ccimprove.metrics import Reading, measure, parse, run_one, verdict


@pytest.mark.parametrize("out, expected", [
    ('{"value": 2.5, "n": 7}\n', (2.5, 7)),
    ('noise first\n{"value": 1}\n\n', (1.0, 1)),
    ("42\n", (42.0, 1)),
])
def test_parse(out, expected):
    assert parse(out) == expected


@pytest.mark.parametrize("out", ["", "hello", "true", '{"value": "x"}', '{"value": 1, "n": -1}', "[1]"])
def test_parse_refuses(out):
    with pytest.raises(ValueError):
        parse(out)


def test_measure_runs_real_commands_with_the_env(app, tmp_path):
    a = load(app)
    a.metrics.append(Metric(name="since", command='echo "$CCIMPROVE_SINCE" >&2; echo 9', better="higher"))
    a.metrics.append(Metric(name="broken", command="echo oops >&2; exit 4", better="higher"))
    a.metrics.append(Metric(name="slow", command="sleep 5", better="higher", timeout=1))
    got = {r.name: r for r in measure(a, command_env(a, since="2026-12-01T00:00:00+00:00"))}
    assert (got["errors"].value, got["errors"].n) == (2.0, 5)
    assert got["since"].value == 9.0
    assert got["broken"].error.startswith("exit 4") and "oops" in got["broken"].error
    assert "timed out" in got["slow"].error


def test_measure_env_carries_since(app):
    a = load(app)
    m = Metric(name="s", command='test "$CCIMPROVE_SINCE" = "X" && echo 1', better="higher")
    assert run_one(m, app, command_env(a, since="X")).value == 1.0


@pytest.mark.parametrize("better, before, after, n, expected", [
    ("lower", 2.0, 1.0, 5, "better"),
    ("lower", 1.0, 2.0, 5, "worse"),
    ("higher", 1.0, 2.0, 5, "better"),
    ("lower", 2.0, 1.8, 5, "flat"),       # inside noise 0.5
    ("lower", 2.0, 2.0, 5, "flat"),
    ("lower", 2.0, 1.0, 2, "too-few"),    # min_n 3
])
def test_verdict(better, before, after, n, expected):
    m = Metric(name="m", command="x", better=better, noise=0.5, min_n=3)
    assert verdict(m, Reading("m", before, 5), Reading("m", after, n)) == expected


def test_verdict_without_baseline_or_with_error():
    m = Metric(name="m", command="x", better="lower")
    assert verdict(m, None, Reading("m", 1.0, 1)) == "no-baseline"
    assert verdict(m, Reading("m", error="boom"), Reading("m", 1.0, 1)) == "no-baseline"
    assert verdict(m, Reading("m", 1.0, 1), Reading("m", error="boom")) == "failed"
