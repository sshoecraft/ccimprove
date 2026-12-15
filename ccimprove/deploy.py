"""Put a change live: the adapter's test, then its deploy command.

Both are the app's own commands, run in the foreground with their output on the
terminal. ccimprove runs them; the cycle session never does. With `auto = false`
the owner is shown the deploy command and asked first.
"""
from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from .adapter import Adapter
from .ledger import now


FAIL_TAIL_LINES = 20


def test(adapter: Adapter, env: dict, log: Path, say: Callable[[str], None] = print) -> dict:
    """Run the app's test with its output in `log`, not on the terminal: a sweep
    prints hundreds of lines the owner does not need unless it fails. On a
    failure the last lines are shown."""
    if not adapter.test:
        return {"status": "none"}
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with open(log, "w") as fh:
        done = subprocess.run(adapter.test, shell=True, cwd=str(adapter.root), env=env,
                              stdout=fh, stderr=subprocess.STDOUT)
    seconds = round(time.monotonic() - started)
    status = "passed" if done.returncode == 0 else "failed"
    result = {"status": status, "exit": done.returncode, "seconds": seconds, "log": str(log)}
    if status == "failed":
        lines = log.read_text(errors="replace").splitlines()[-FAIL_TAIL_LINES:]
        say(f"the app's test failed (exit {done.returncode}, {seconds}s); last lines of {log}:")
        for line in lines:
            say(f"    {line}")
    return result


def deploy(adapter: Adapter, env: dict, interactive: bool,
           ask: Callable[[str], str] = input, say: Callable[[str], None] = print) -> dict:
    """status: live (no deploy command: live once made), deployed, failed,
    declined, or waiting (auto = false and no terminal to ask on)."""
    if not adapter.deploy:
        return {"status": "live", "at": now()}
    if not adapter.deploy_auto:
        say(f"deploy command: {adapter.deploy}")
        if not interactive:
            say("[deploy].auto is false and there is no terminal to ask on: the change is made, not deployed")
            return {"status": "waiting"}
        answer = ask("Deploy now? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            return {"status": "declined"}
    done = subprocess.run(adapter.deploy, shell=True, cwd=str(adapter.root), env=env)
    if done.returncode != 0:
        return {"status": "failed", "exit": done.returncode}
    return {"status": "deployed", "at": now()}
