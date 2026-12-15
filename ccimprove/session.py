"""A cycle session: one ccloop run in the app root, ccloop unmodified.

Built the way ccdirector starts its director (ccenv, ccdirector/session.py):
everything ccimprove needs passes through ccloop's own configuration.
- The task text is ccloop's task; the criteria say the cycle ends when
  `ccimprove report` has accepted its report (that writes ccloop's
  `criteria-met` marker, and ccloop then ends the session itself).
- The edit guard is a PreToolUse hook plus deny rules, as `--settings` JSON
  through CCLOOP_SETTINGS. Deny rules hold in every permission mode, including
  the bypassPermissions ccloop uses.
- Interactive by default, in the foreground of the terminal `run` is in, so the
  owner sees the session and can type into it. `--headless` is for running with
  no terminal.

ccloop prints its run id only to stderr, which the TUI shares, so the run is
found afterwards by a marker line in its task.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from .adapter import FOLDER, Adapter
from .scope import MATCHER

MARKER = "ccimprove-cycle:"
#: ccloop's exit statuses when the user ended the run: no at its relaunch
#: prompt, and Ctrl-C.
USER_STOPPED = (3, 130)


class SessionError(RuntimeError):
    pass


@dataclass
class Run:
    returncode: int
    folder: Path | None

    @property
    def stopped_by_user(self) -> bool:
        return self.returncode in USER_STOPPED


def ccloop() -> str:
    path = shutil.which("ccloop")
    if not path:
        raise SessionError("ccloop is not on PATH; install ccenv (https://github.com/sshoecraft/ccenv)")
    return path


def rule_path(pattern: str, root: Path) -> str:
    """A permission-rule path: `//` starts an absolute path; `/x` would be
    relative to the settings source."""
    if pattern.startswith("~"):
        pattern = os.path.expanduser(pattern)
    if not pattern.startswith("/"):
        pattern = str(root / pattern)
    return "//" + pattern.lstrip("/")


def hook_command() -> str:
    return f"{shlex.quote(sys.executable)} -m ccimprove.cli hook scope"


def settings(adapter: Adapter) -> str:
    """Deny edits to .ccimprove/ and to never_touch; the scope hook does the rest.
    Claude Code checks every file-editing tool against `Edit(...)` rules, so one
    rule per path covers Edit, Write, MultiEdit and NotebookEdit."""
    deny = [f"Edit({rule_path(FOLDER + '/**', adapter.root)})"]
    deny += [f"Edit({rule_path(p, adapter.root)})" for p in adapter.never_touch]
    return json.dumps({
        "permissions": {"deny": deny},
        "hooks": {"PreToolUse": [{"matcher": MATCHER, "hooks": [
            {"type": "command", "command": hook_command(), "timeout": 30}]}]},
    })


def environment(adapter: Adapter, cycle: int, since: str) -> dict:
    env = dict(os.environ)
    # A nested Claude Code refuses to start under one.
    env.pop("CLAUDECODE", None)
    if env.get("CCLOOP_SETTINGS"):
        raise SessionError("CCLOOP_SETTINGS is already set; ccimprove needs it for the cycle "
                           "session's edit guard. Unset it and run again.")
    env["CCLOOP_SETTINGS"] = settings(adapter)
    env["CCIMPROVE_ROOT"] = str(adapter.root)
    env["CCIMPROVE_CYCLE"] = str(cycle)
    env["CCIMPROVE_SINCE"] = since
    return env


def find_run(root: Path, marker: str) -> Path | None:
    folder = root / ".ccloop" / "runs"
    if not folder.is_dir():
        return None
    for run in folder.iterdir():
        task = run / "task.md"
        if task.is_file() and marker in task.read_text(errors="replace"):
            return run
    return None


def flags(headless: bool, model: str = "", effort: str = "", cutoff: int | None = None) -> list[str]:
    out = ["--headless"] if headless else ["--interactive"]
    if model:
        out.append(f"--model={model}")
    if effort:
        out.append(f"--effort={effort}")
    if cutoff is not None:
        out.append(f"--cutoff={cutoff}")
    return out


CRITERIA = ("`ccimprove report` has accepted this cycle's report: it printed \"report accepted\". "
            "Nothing else ends this cycle.")


def start(adapter: Adapter, cycle: int, since: str, task: str, headless: bool = False,
          model: str = "", effort: str = "", cutoff: int | None = None) -> Run:
    """Run the cycle's ccloop in the foreground; return when it exits."""
    marker = f"{MARKER} {adapter.name} {cycle} {uuid.uuid4()}"
    argv = [ccloop(), *flags(headless, model, effort, cutoff), CRITERIA, f"{task}\n\n{marker}\n"]
    done = subprocess.run(argv, cwd=str(adapter.root), env=environment(adapter, cycle, since))
    return Run(returncode=done.returncode, folder=find_run(adapter.root, marker))
