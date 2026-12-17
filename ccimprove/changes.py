"""What a cycle session actually changed, without git.

Before the session starts, `snapshot` records the size and modification time of
every file the session may write (`[change].may_change` and `[change].records`,
less `never_touch`); after it ends, a second snapshot is compared with the
first. The difference is what changed during the session, so edits the owner
made before the cycle are not counted. ccimprove reads the app's files here and
writes nothing: an app need not use git, and its tree is its own.

The difference is split: files matching `records` are the session's own
records (`records_written`), not a change to the app; the rest
(`files_changed`) are compared with the report's `files`. That also catches
files changed by a session that sent no report, or reported `"changed": false`.

AppleDouble files (`._name`, written by macOS beside a file on a share that
cannot hold its extended attributes) are never counted: they are metadata the
OS rewrites, not anything a session wrote.

What it cannot tell apart: a file in `may_change` written during the session
by something other than the session (the app itself, a test run writing
output). Those show as changed too; they are recorded, not refused.
"""
from __future__ import annotations

import os
from pathlib import Path

from .adapter import FOLDER, Adapter
from .scope import GLOB_CHARS, absolute, glob_regex, matches

#: Directories never walked: version control, ccimprove's and ccloop's own
#: state, and caches a test run rewrites on every run.
SKIP_DIRS = {".git", ".hg", ".svn", FOLDER, ".ccloop", "__pycache__", ".pytest_cache",
             ".mypy_cache", ".ruff_cache", "node_modules"}
#: Name prefix of macOS AppleDouble files.
APPLEDOUBLE = "._"


def walk_roots(patterns: list[str]) -> list[str]:
    """The directory (or file) each absolute pattern is rooted at: the part
    before its first glob character, cut back to a whole path component."""
    out = []
    for p in patterns:
        cut = min([p.find(c) for c in GLOB_CHARS if c in p] or [len(p)])
        head = p[:cut]
        out.append(head if cut == len(p) else os.path.dirname(head) or "/")
    return sorted(set(out))


def snapshot(adapter: Adapter) -> dict[str, tuple[int, int]]:
    """{real path: (size, mtime_ns)} for every file the session may write."""
    root = Path(os.path.realpath(adapter.root))
    patterns = adapter.may_change + adapter.records
    may = [glob_regex(absolute(p, root)) for p in patterns]
    never = [glob_regex(absolute(p, root)) for p in adapter.never_touch]

    def wanted(path: str) -> bool:
        if os.path.basename(path).startswith(APPLEDOUBLE):
            return False
        return any(r.match(path) for r in may) and not any(r.match(path) for r in never)

    files: dict[str, tuple[int, int]] = {}

    def add(path: str) -> None:
        if path in files or not wanted(path):
            return
        try:
            st = os.stat(path)
        except OSError:
            return
        files[path] = (st.st_size, st.st_mtime_ns)

    for start in walk_roots([absolute(p, root) for p in patterns]):
        if os.path.isfile(start):
            add(os.path.realpath(start))
            continue
        for folder, dirs, names in os.walk(start):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            real = os.path.realpath(folder)
            for name in names:
                add(os.path.join(real, name))
    return files


def changed(before: dict, after: dict) -> list[str]:
    """Real paths added, removed or modified between two snapshots."""
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def shown(path: str, root: Path) -> str:
    """A path relative to the app root when it is inside it, else absolute."""
    real = os.path.realpath(root)
    return os.path.relpath(path, real) if path.startswith(real + os.sep) else path


def compare(actual: list[str], reported: list[str], root: Path, records: list[str] | None = None) -> dict:
    """The files that changed, less the session's records, set against the
    report's `files`; and the records written."""
    real = Path(os.path.realpath(root))
    claimed = {os.path.realpath(p if os.path.isabs(os.path.expanduser(p)) else real / p)
               for p in (os.path.expanduser(f) for f in reported)}
    written = [p for p in actual if matches(p, records or [], real)]
    changed_files = [p for p in actual if p not in written]
    return {
        "files_changed": [shown(p, root) for p in changed_files],
        "files_unreported": [shown(p, root) for p in changed_files if p not in claimed],
        "records_written": [shown(p, root) for p in written],
    }
