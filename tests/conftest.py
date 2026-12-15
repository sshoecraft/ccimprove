from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

ADAPTER = """
[app]
name = "toy"
prompt = ".ccimprove/cycle.md"
test = "true"

[change]
may_change = ["src/**", "CHANGELOG.md"]
never_touch = ["src/secret.py"]

[evidence]
wait = "echo something happened; exit 3"
ready = [3]
again = [0]

[[metric]]
name = "errors"
command = "echo '{\\"value\\": 2, \\"n\\": 5}'"
better = "lower"
noise = 0.5
min_n = 3
"""


def make_app(root: Path, adapter: str = ADAPTER) -> Path:
    folder = root / ".ccimprove"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "adapter.toml").write_text(textwrap.dedent(adapter))
    (folder / "cycle.md").write_text("toy rules\n")
    (root / "src").mkdir(exist_ok=True)
    return root


@pytest.fixture
def app(tmp_path: Path) -> Path:
    return make_app(tmp_path / "app")
