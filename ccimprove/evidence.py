"""Wait for evidence: run the adapter's `wait` command until it says there is some.

The wait command blocks for as long as it likes and its stdout is the digest a
cycle session starts from. It is run, never streamed: the digest is the only
part of the evidence that reaches a model, and it is cut to DIGEST_CHARS.
"""
from __future__ import annotations

import subprocess
import time
from collections.abc import Callable

from .adapter import Adapter

DIGEST_CHARS = 4000
BACKOFF_FIRST = 15
BACKOFF_MAX = 900


class NoWait(Exception):
    pass


def tail(text: str, limit: int = DIGEST_CHARS) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return "… (earlier output cut)\n" + text[-limit:]


def wait(adapter: Adapter, env: dict, say: Callable[[str], None] = print,
         outage: Callable[[dict], None] = lambda entry: None,
         sleep: Callable[[float], None] = time.sleep, until: float | None = None) -> str | None:
    """Block until the wait command exits with a `ready` code; return its digest.

    `again` codes call it again at once. Any other exit is an outage: reported,
    recorded through `outage`, and retried after a pause that starts at 15 s and
    doubles to 15 min, so a broken wait command never spins.

    `until` (epoch seconds): return None instead of calling the command again
    once this time has passed. It is checked only between calls, so a command
    that blocks long returns late."""
    if not adapter.wait:
        raise NoWait("[evidence].wait is empty; `run` needs a command that waits for evidence")
    pause = BACKOFF_FIRST
    while True:
        if until is not None and time.time() >= until:
            return None
        done = subprocess.run(adapter.wait, shell=True, cwd=str(adapter.root), env=env,
                              capture_output=True, text=True)
        code = done.returncode
        if code in adapter.ready:
            return tail(done.stdout) or f"(the wait command exited {code} and printed nothing)"
        if code in adapter.again:
            pause = BACKOFF_FIRST
            continue
        detail = tail((done.stderr or done.stdout), 400)
        say(f"evidence wait exited {code} (not in ready {adapter.ready} or again {adapter.again}); "
            f"retrying in {pause}s: {detail}")
        outage({"kind": "outage", "command": adapter.wait, "exit": code, "output": detail})
        sleep(pause if until is None else max(0.0, min(pause, until - time.time())))
        pause = min(pause * 2, BACKOFF_MAX)
