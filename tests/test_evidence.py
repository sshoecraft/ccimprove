from __future__ import annotations

import pytest

from ccimprove.adapter import command_env, load
from ccimprove.evidence import DIGEST_CHARS, NoWait, tail, wait


def test_ready_returns_digest(app):
    a = load(app)
    assert wait(a, command_env(a)) == "something happened"


def test_again_calls_again_then_ready(app, tmp_path):
    a = load(app)
    counter = tmp_path / "count"
    # exits 0 (again) twice, then 3 (ready)
    a.wait = (f'n=$(cat {counter} 2>/dev/null || echo 0); n=$((n+1)); echo $n > {counter}; '
              f'if [ $n -lt 3 ]; then exit 0; fi; echo third; exit 3')
    assert wait(a, command_env(a), sleep=lambda s: None) == "third"
    assert counter.read_text().strip() == "3"


def test_outage_backs_off_and_is_recorded(app, tmp_path):
    a = load(app)
    counter = tmp_path / "count"
    a.wait = (f'n=$(cat {counter} 2>/dev/null || echo 0); n=$((n+1)); echo $n > {counter}; '
              f'if [ $n -lt 4 ]; then echo down >&2; exit 7; fi; echo up; exit 3')
    pauses, outages, said = [], [], []
    assert wait(a, command_env(a), say=said.append, outage=outages.append, sleep=pauses.append) == "up"
    assert pauses == [15, 30, 60]
    assert [o["exit"] for o in outages] == [7, 7, 7] and outages[0]["output"] == "down"
    assert "exited 7" in said[0]


def test_empty_wait_is_refused(app):
    a = load(app)
    a.wait = ""
    with pytest.raises(NoWait):
        wait(a, command_env(a))


def test_digest_is_cut_to_its_tail():
    text = "x" * (DIGEST_CHARS + 100) + "END"
    out = tail(text)
    assert out.endswith("END") and out.startswith("… (earlier output cut)") and len(out) < DIGEST_CHARS + 40
