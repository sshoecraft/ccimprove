"""The edit guard for a cycle session: a Claude Code PreToolUse hook.

`run` registers it for the cycle session only (through ccloop's CCLOOP_SETTINGS).
It sees every Edit, Write, MultiEdit and NotebookEdit before it happens and
refuses one whose file is:
- inside the app's `.ccimprove/` (the adapter, the ledger: what judges the cycle);
- matched by `[change].never_touch`;
- matched by neither `[change].may_change` nor `[change].records`.
It fails closed: an adapter it cannot read refuses every edit.

A shell command that writes files (`sed -i`, a redirect) is not a tool call this
hook sees; the cycle prompt forbids that. Inside `may_change`, `changes` catches
it after the session (a file changed that the report does not list); outside
`may_change` nothing does: this is a guard, not a sandbox.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from .adapter import FOLDER, AdapterError, load

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
MATCHER = "|".join(EDIT_TOOLS)


def glob_regex(pattern: str) -> re.Pattern:
    """Glob to regex: `**` matches across directories, `*` and `?` within one."""
    out = []
    i = 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif c == "*":
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(c))
            i += 1
    return re.compile("".join(out) + r"\Z")


GLOB_CHARS = "*?["


def real_prefix(pattern: str) -> str:
    """Resolve symlinks in the part of an absolute pattern before its first glob
    character, so /src/x/** and /System/Volumes/Data/src/x/** (macOS, /src a
    symlink) are the same pattern, as the paths Claude Code reports will be."""
    cut = min([pattern.find(c) for c in GLOB_CHARS if c in pattern] or [len(pattern)])
    head, rest = pattern[:cut], pattern[cut:]
    folder, partial = os.path.split(head) if rest else (head, "")
    resolved = os.path.realpath(folder) if folder else folder
    return os.path.join(resolved, partial) + rest if rest else resolved


def absolute(pattern: str, root: Path) -> str:
    if pattern.startswith("~"):
        pattern = os.path.expanduser(pattern)
    if not pattern.startswith("/"):
        pattern = str(root / pattern)
    return real_prefix(pattern)


def matches(path: str, patterns: list[str], root: Path) -> bool:
    return any(glob_regex(absolute(p, root)).match(path) for p in patterns)


def decide(path: str, root: Path, may_change: list[str], never_touch: list[str],
           records: list[str] | None = None) -> str | None:
    """None if the edit may go ahead, else the reason it may not."""
    path = os.path.realpath(path)
    root = Path(os.path.realpath(root))
    records = records or []
    own = str(root / FOLDER)
    if path == own or path.startswith(own + os.sep):
        return f"{path} is in {FOLDER}/, which holds what judges this cycle; a cycle never edits it"
    if matches(path, never_touch, root):
        return f"{path} matches [change].never_touch in the adapter"
    if not matches(path, may_change, root) and not matches(path, records, root):
        allowed = f"[change].may_change ({', '.join(may_change) or 'nothing'})"
        if records:
            allowed += f" and [change].records ({', '.join(records)})"
        return (f"{path} is outside {allowed}; "
                "if the cause is there, say so in the report's `upstream` field instead")
    return None


def target(tool_input: dict) -> str:
    return str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")


def hook(stdin=None) -> int:
    """Read the hook payload; exit 0 to allow, 2 (reason on stderr) to refuse."""
    root_env = os.environ.get("CCIMPROVE_ROOT")
    if not root_env:
        return 0
    try:
        payload = json.load(stdin or sys.stdin)
    except ValueError:
        print("ccimprove scope hook: unreadable hook input; refusing", file=sys.stderr)
        return 2
    if payload.get("tool_name") not in EDIT_TOOLS:
        return 0
    path = target(payload.get("tool_input") or {})
    if not path:
        return 0
    root = Path(root_env)
    try:
        adapter = load(root)
    except AdapterError as exc:
        print(f"ccimprove scope hook: cannot read the adapter, refusing every edit: {exc}", file=sys.stderr)
        return 2
    reason = decide(path, root, adapter.may_change, adapter.never_touch, adapter.records)
    if reason:
        print(f"ccimprove: refused: {reason}", file=sys.stderr)
        return 2
    return 0
