"""The ledger (`.ccimprove/ledger.jsonl`) and the run lock (`.ccimprove/run.lock`).

The ledger is append-only, one JSON object per line, and is the only state
`run` keeps: a run stopped at any point (Ctrl-C, a crash, a reboot) starts again
from what it says. Entry kinds:

- `measure`: the metrics at one moment, and the window they cover;
- `outage`: the evidence wait failed (exit code not in ready or again);
- `cycle`: one cycle: its report, test result, deploy and the metrics before it;
- `verdict`: a deployed change judged on the evidence since it went live.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

LEDGER = "ledger.jsonl"
LOCK = "run.lock"
AWAITING = "awaiting-verdict"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Ledger:
    def __init__(self, folder: Path):
        self.path = folder / LEDGER

    def append(self, entry: dict) -> dict:
        entry = {"ts": now(), **entry}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=False) + "\n")
        return entry

    def entries(self) -> list[dict]:
        if not self.path.is_file():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict):
                out.append(item)
        return out

    def cycles(self) -> list[dict]:
        return [e for e in self.entries() if e.get("kind") == "cycle"]

    def next_cycle(self) -> int:
        return max((int(e.get("cycle", 0)) for e in self.cycles()), default=0) + 1

    def last_live(self) -> str | None:
        """When the newest change went live: the window every measure starts from."""
        for e in reversed(self.cycles()):
            at = (e.get("deploy") or {}).get("at")
            if at:
                return at
        return None

    def pending(self) -> dict | None:
        """The newest cycle whose change is live and still waiting for its verdict."""
        judged = {e.get("cycle") for e in self.entries() if e.get("kind") == "verdict"}
        for e in reversed(self.cycles()):
            if e.get("status") == AWAITING and e.get("cycle") not in judged:
                return e
        return None

    def last_cycle(self) -> dict | None:
        cycles = self.cycles()
        return cycles[-1] if cycles else None

    def verdict(self, cycle: int) -> dict | None:
        for e in reversed(self.entries()):
            if e.get("kind") == "verdict" and e.get("cycle") == cycle:
                return e
        return None


class LockHeld(Exception):
    pass


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class Lock:
    """One `run` per app tree. A lock left by a process that is gone is taken over."""

    def __init__(self, folder: Path):
        self.path = folder / LOCK
        self.held = False

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in (1, 2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                try:
                    pid = int(self.path.read_text().split()[0])
                except (OSError, ValueError, IndexError):
                    pid = 0
                if pid and pid_alive(pid):
                    raise LockHeld(f"ccimprove run is already running here (pid {pid}, {self.path})")
                self.path.unlink(missing_ok=True)
                continue
            with os.fdopen(fd, "w") as fh:
                fh.write(f"{os.getpid()} {now()}\n")
            self.held = True
            return
        raise LockHeld(f"could not take {self.path}")

    def release(self) -> None:
        if self.held:
            self.path.unlink(missing_ok=True)
            self.held = False
