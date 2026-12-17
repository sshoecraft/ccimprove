from __future__ import annotations

import io
import json
import os
from pathlib import Path

import pytest

from ccimprove.scope import decide, glob_regex, hook


@pytest.mark.parametrize("pattern, path, ok", [
    ("/a/src/**", "/a/src/x.py", True),
    ("/a/src/**", "/a/src/d/e/x.py", True),
    ("/a/src/*", "/a/src/d/x.py", False),
    ("/a/**/*.py", "/a/x.py", True),
    ("/a/**/*.py", "/a/b/c/x.py", True),
    ("/a/CHANGELOG.md", "/a/CHANGELOG.md", True),
    ("/a/CHANGELOG.md", "/a/CHANGELOG.mdx", False),
    ("/a/te?t.py", "/a/test.py", True),
])
def test_glob(pattern, path, ok):
    assert bool(glob_regex(pattern).match(path)) is ok


def test_decide(app):
    may, never = ["src/**", "CHANGELOG.md", "/elsewhere/base/**"], ["src/secret.py"]
    assert decide(str(app / "src/x.py"), app, may, never) is None
    assert decide(str(app / "CHANGELOG.md"), app, may, never) is None
    assert decide("/elsewhere/base/lib.py", app, may, never) is None
    assert "never_touch" in decide(str(app / "src/secret.py"), app, may, never)
    assert "outside" in decide(str(app / "README.md"), app, may, never)
    assert ".ccimprove/" in decide(str(app / ".ccimprove/adapter.toml"), app, ["**"], [])


def test_decide_allows_records(app):
    records = ["reviews/**"]
    assert decide(str(app / "reviews/learning.jsonl"), app, [], [], records) is None
    assert decide(str(app / "reviews/x"), app, [], ["reviews/x"], records) is not None
    refused = decide(str(app / "src/x.py"), app, [], [], records)
    assert "[change].may_change (nothing) and [change].records (reviews/**)" in refused
    assert ".ccimprove/" in decide(str(app / ".ccimprove/ledger.jsonl"), app, [], [], [".ccimprove/**"])


def test_hook_allows_records(app, monkeypatch):
    adapter = app / ".ccimprove/adapter.toml"
    adapter.write_text(adapter.read_text().replace('never_touch', 'records = ["reviews/**"]\nnever_touch'))
    assert run_hook(app, "Write", str(app / "reviews/learning.jsonl"), monkeypatch) == 0
    assert run_hook(app, "Write", str(app / "README.md"), monkeypatch) == 2


def test_decide_sees_through_symlinks(tmp_path, app):
    link = tmp_path / "link"
    link.symlink_to(app)
    # the adapter names the real tree, Claude Code reports the path through the link
    assert decide(str(link / "src/x.py"), app, ["src/**"], []) is None
    assert decide(str(link / "README.md"), app, ["src/**"], []) is not None


def run_hook(app, tool, path, monkeypatch, root=True):
    if root:
        monkeypatch.setenv("CCIMPROVE_ROOT", str(app))
    else:
        monkeypatch.delenv("CCIMPROVE_ROOT", raising=False)
    payload = {"tool_name": tool, "tool_input": {"file_path": path}}
    return hook(io.StringIO(json.dumps(payload)))


def test_hook(app, monkeypatch, capsys):
    assert run_hook(app, "Edit", str(app / "src/x.py"), monkeypatch) == 0
    assert run_hook(app, "Write", str(app / "README.md"), monkeypatch) == 2
    assert "refused" in capsys.readouterr().err
    assert run_hook(app, "Read", str(app / "README.md"), monkeypatch) == 0
    assert run_hook(app, "Edit", str(app / "README.md"), monkeypatch, root=False) == 0


def test_hook_fails_closed(app, monkeypatch, capsys):
    (app / ".ccimprove/adapter.toml").write_text("not = [toml")
    assert run_hook(app, "Edit", str(app / "src/x.py"), monkeypatch) == 2
    assert "refusing every edit" in capsys.readouterr().err
