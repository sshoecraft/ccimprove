"""Run an adapter's metrics and judge a change on them.

A metric is the app's own shell command. ccimprove knows nothing of what it
measures: only its name, whether higher or lower is better, how big a change is
noise, and how many samples a verdict needs.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .adapter import Adapter, Metric

ERROR_TAIL = 400


@dataclass
class Reading:
    name: str
    value: float | None = None
    n: int = 0
    error: str = ""

    def as_dict(self) -> dict:
        if self.error:
            return {"error": self.error}
        return {"value": self.value, "n": self.n}

    @classmethod
    def from_dict(cls, name: str, data: dict | None) -> Reading:
        data = data or {}
        if data.get("error") or data.get("value") is None:
            return cls(name=name, error=data.get("error", "no reading"))
        return cls(name=name, value=float(data["value"]), n=int(data.get("n", 1)))


def parse(stdout: str) -> tuple[float, int]:
    """The last non-empty line: {"value": x, "n": k} (n defaults to 1) or a bare number."""
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not lines:
        raise ValueError("printed nothing")
    last = lines[-1]
    try:
        data = json.loads(last)
    except ValueError as exc:
        raise ValueError(f"last line is neither JSON nor a number: {last[:200]!r}") from exc
    if isinstance(data, bool):
        raise ValueError(f"last line is a boolean, not a number: {last!r}")
    if isinstance(data, (int, float)):
        return float(data), 1
    if isinstance(data, dict):
        value = data.get("value")
        n = data.get("n", 1)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"\"value\" must be a number: {last[:200]!r}")
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            raise ValueError(f"\"n\" must be a whole number of 0 or more: {last[:200]!r}")
        return float(value), n
    raise ValueError(f"last line is neither JSON object nor number: {last[:200]!r}")


def run_one(metric: Metric, root: Path, env: dict) -> Reading:
    try:
        done = subprocess.run(metric.command, shell=True, cwd=str(root), env=env,
                              capture_output=True, text=True, timeout=metric.timeout)
    except subprocess.TimeoutExpired:
        return Reading(metric.name, error=f"timed out after {metric.timeout}s")
    if done.returncode != 0:
        tail = (done.stderr or done.stdout).strip()[-ERROR_TAIL:]
        return Reading(metric.name, error=f"exit {done.returncode}: {tail}")
    try:
        value, n = parse(done.stdout)
    except ValueError as exc:
        return Reading(metric.name, error=str(exc))
    return Reading(metric.name, value=value, n=n)


def measure(adapter: Adapter, env: dict, names: list[str] | None = None) -> list[Reading]:
    chosen = [m for m in adapter.metrics if names is None or m.name in names]
    return [run_one(m, adapter.root, env) for m in chosen]


def verdict(metric: Metric, before: Reading | None, after: Reading) -> str:
    """better, worse, flat, too-few, no-baseline or failed."""
    if after.error:
        return "failed"
    if after.n < metric.min_n:
        return "too-few"
    if before is None or before.error or before.value is None:
        return "no-baseline"
    delta = after.value - before.value
    if abs(delta) < metric.noise or delta == 0:
        return "flat"
    improved = delta > 0 if metric.better == "higher" else delta < 0
    return "better" if improved else "worse"


UNKNOWN = ("too-few", "no-baseline", "failed")


def outcome(verdicts: dict[str, str], named: list[str]) -> str:
    """The cycle's outcome from every metric's verdict. The session named the
    metrics its change should move, but it does not choose what judges it: a
    metric it did not name that got worse makes the cycle regressed all the same.

    regressed: any metric worse; improved: none worse and a named one better;
    inconclusive: none worse or better and a named one could not be judged;
    flat: otherwise."""
    if any(v == "worse" for v in verdicts.values()):
        return "regressed"
    if any(verdicts.get(n) == "better" for n in named):
        return "improved"
    if any(verdicts.get(n) in UNKNOWN for n in named):
        return "inconclusive"
    return "flat"


def table(readings: list[Reading], adapter: Adapter) -> str:
    width = max([len(r.name) for r in readings] + [6])
    rows = [f"{'metric':{width}}  {'value':>12}  {'n':>6}  better"]
    for r in readings:
        m = adapter.metric(r.name)
        if r.error:
            rows.append(f"{r.name:{width}}  ERROR  {r.error}")
        else:
            rows.append(f"{r.name:{width}}  {r.value:12.4g}  {r.n:6d}  {m.better if m else ''}")
    return "\n".join(rows)
