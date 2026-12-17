"""`ccimprove report`: how a cycle session ends its cycle.

The session pipes one JSON object to `ccimprove report`. It is checked against
the adapter; if it passes it is stored as `.ccimprove/cycles/<n>/report.json`
and ccloop's `criteria-met` marker is written, which is what ends the session.
If it fails, every problem is printed and nothing is written, so the session
fixes it and sends it again. A cycle is only over when its report says what
was found and what was changed.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from .adapter import FOLDER, Adapter, AdapterError, load
from .scope import matches

#: field: (type, required when changed, required when not changed, what it says)
FIELDS = {
    "changed": ("bool", True, True, "true if this cycle changed files, false if it changed nothing "
                "(records it wrote in [change].records are not a change)"),
    "cause": ("str", True, True, "what the evidence showed and the cause found, or why none was found"),
    "change": ("str", True, False, "what was changed and why that addresses the cause"),
    "files": ("list[str]", True, False,
              "every file the change touched, records excluded; checked against the files that "
              "actually changed"),
    "tests": ("str", True, False, "the tests run and their result"),
    "metrics": ("list[str]", True, False,
                "names of the adapter's metrics this change should move: what the verdict waits on. "
                "Every metric is judged, and any that gets worse makes the cycle regressed"
                " (and stops the loop, unless the adapter sets that metric's stops = false)"),
    "upstream": ("str", False, False, "a cause found outside [change].may_change, for whoever owns it"),
    "next": ("str", False, False, "the open hypothesis, if any, for the next cycle"),
}


def report_path(root: Path, cycle: int | str) -> Path:
    return root / FOLDER / "cycles" / str(cycle) / "report.json"


def check(report, adapter: Adapter) -> list[str]:
    if not isinstance(report, dict):
        return ["the report must be one JSON object"]
    problems = []
    for key in report:
        if key not in FIELDS:
            problems.append(f"{key}: unknown field (known: {', '.join(FIELDS)})")
    changed = report.get("changed")
    if not isinstance(changed, bool):
        problems.append("changed: required, true or false")
        changed = True
    for key, (kind, need_changed, need_unchanged, _) in FIELDS.items():
        if key == "changed":
            continue
        required = need_changed if changed else need_unchanged
        value = report.get(key)
        if value is None:
            if required:
                problems.append(f"{key}: required when changed is {str(changed).lower()}")
            continue
        if kind == "str" and not (isinstance(value, str) and value.strip()):
            problems.append(f"{key}: must be non-empty text")
        if kind == "list[str]" and not (isinstance(value, list) and value
                                         and all(isinstance(v, str) and v for v in value)):
            problems.append(f"{key}: must be a non-empty list of strings")
    files = report.get("files")
    if isinstance(files, list) and adapter.records:
        root = Path(os.path.realpath(adapter.root))
        for f in files:
            if not isinstance(f, str) or not f:
                continue
            path = os.path.expanduser(f)
            path = os.path.realpath(path if os.path.isabs(path) else root / path)
            if matches(path, adapter.records, root):
                problems.append(f"files: {f!r} is a record ([change].records), not a change to the app; "
                                "list only the change's files, and if records are all you wrote, "
                                "the report is \"changed\": false")
    names = report.get("metrics")
    if isinstance(names, list):
        known = [m.name for m in adapter.metrics]
        for name in names:
            if isinstance(name, str) and name not in known:
                problems.append(f"metrics: {name!r} is not a metric in the adapter (known: {', '.join(known)})")
    return problems


def load_report(root: Path, cycle: int | str) -> dict | None:
    path = report_path(root, cycle)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text())
    except ValueError:
        return None


def main(stdin=None) -> int:
    root_env = os.environ.get("CCIMPROVE_ROOT")
    cycle = os.environ.get("CCIMPROVE_CYCLE")
    run_id = os.environ.get("CCLOOP_RUN_ID")
    if not (root_env and cycle and run_id):
        print("ccimprove report: only a cycle session started by `ccimprove run` sends a report "
              "(CCIMPROVE_ROOT, CCIMPROVE_CYCLE and CCLOOP_RUN_ID must be set)", file=sys.stderr)
        return 2
    root = Path(root_env)
    run_dir = root / ".ccloop" / "runs" / run_id
    if not run_dir.is_dir():
        print(f"ccimprove report: no ccloop run folder at {run_dir}", file=sys.stderr)
        return 2
    try:
        adapter = load(root)
    except AdapterError as exc:
        print(f"ccimprove report: {exc}", file=sys.stderr)
        return 2
    text = (stdin or sys.stdin).read()
    try:
        report = json.loads(text)
    except ValueError as exc:
        print(f"ccimprove report: not JSON ({exc}); send one JSON object on stdin", file=sys.stderr)
        return 1
    problems = check(report, adapter)
    if problems:
        print("ccimprove report: refused, fix all of these and send it again:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    path = report_path(root, cycle)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n")
    (run_dir / "criteria-met").write_text("YES\n")
    print(f"report accepted: cycle {cycle} is complete. Stop now; ccimprove takes it from here.")
    return 0
