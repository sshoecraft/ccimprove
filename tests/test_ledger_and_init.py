from __future__ import annotations

import json
import os
import subprocess

import pytest

from ccimprove.adapter import load
from ccimprove.cli import main
from ccimprove.ledger import AWAITING, Ledger, Lock, LockHeld
from ccimprove.session import settings


def test_ledger_tracks_cycles(tmp_path):
    led = Ledger(tmp_path)
    assert led.next_cycle() == 1 and led.pending() is None and led.last_live() is None
    led.append({"kind": "cycle", "cycle": 1, "status": "no-change"})
    led.append({"kind": "cycle", "cycle": 2, "status": AWAITING, "deploy": {"status": "live", "at": "T2"}})
    assert led.next_cycle() == 3
    assert led.last_live() == "T2"
    assert led.pending()["cycle"] == 2
    led.append({"kind": "verdict", "cycle": 2, "verdicts": {"m": "better"}})
    assert led.pending() is None
    assert led.verdict(2)["verdicts"] == {"m": "better"}
    with open(led.path, "a") as fh:
        fh.write("torn line {\n")
    assert len(led.entries()) == 3


def test_lock(tmp_path):
    first = Lock(tmp_path)
    first.acquire()
    with pytest.raises(LockHeld):
        Lock(tmp_path).acquire()
    first.release()
    assert not first.path.exists()


def test_stale_lock_is_taken_over(tmp_path):
    dead = subprocess.Popen(["true"])
    dead.wait()
    (tmp_path / "run.lock").write_text(f"{dead.pid} then\n")
    lock = Lock(tmp_path)
    lock.acquire()
    assert lock.path.read_text().split()[0] == str(os.getpid())
    lock.release()


def test_init_writes_templates_and_refuses_to_overwrite(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0
    assert (tmp_path / ".ccimprove/adapter.toml").is_file()
    assert (tmp_path / ".ccimprove/cycle.md").is_file()
    assert main(["init"]) == 1
    assert "not overwritten" in capsys.readouterr().err
    # the template loads as it stands (the CHANGE-ME metric is a valid field, just not a real command)
    load(tmp_path)


def test_measure_cli(app, monkeypatch, capsys):
    monkeypatch.chdir(app)
    assert main(["measure", "--since", "2026-12-01T00:00:00"]) == 0
    out = capsys.readouterr().out
    assert "since 2026-12-01T00:00:00+00:00" in out and "errors" in out
    entry = Ledger(app / ".ccimprove").entries()[-1]
    assert entry["kind"] == "measure" and entry["metrics"]["errors"] == {"value": 2.0, "n": 5}


def test_settings_deny_and_hook(app):
    data = json.loads(settings(load(app)))
    deny = data["permissions"]["deny"]
    assert f"Edit(//{str(app).lstrip('/')}/.ccimprove/**)" in deny
    assert f"Edit(//{str(app).lstrip('/')}/src/secret.py)" in deny
    hook = data["hooks"]["PreToolUse"][0]
    assert hook["matcher"] == "Edit|Write|MultiEdit|NotebookEdit"
    assert hook["hooks"][0]["command"].endswith("-m ccimprove.cli hook scope")
