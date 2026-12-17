"""An app's adapter: `<app>/.ccimprove/adapter.toml`.

The adapter is the whole contract between ccimprove and an app. The app writes
it (its own session, from docs/adapter.md); ccimprove only reads it. SCHEMA is
the one description of every field: `load` validates against it and the docs
describe it field by field, so the two cannot disagree about what a field is.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

FOLDER = ".ccimprove"
ADAPTER = "adapter.toml"

#: Every section and field: (type, required, default, what it is for).
#: A type of "metrics" marks the `[[metric]]` array of tables.
SCHEMA = {
    "app": {
        "name": ("str", True, None, "the app's name, shown in every line ccimprove prints"),
        "prompt": ("str", False, ".ccimprove/cycle.md",
                   "the app's own rules for a cycle session, relative to the app root"),
        "test": ("str", False, "",
                 "shell command that must exit 0 before a change counts; empty = no test"),
    },
    "change": {
        "may_change": ("list[str]", True, None,
                       "globs a cycle session may edit; relative to the app root, or absolute"),
        "never_touch": ("list[str]", False, [],
                        "globs a cycle session may never edit, even where may_change or records matches"),
        "records": ("list[str]", False, [],
                    "globs a cycle session may write as its own records (a review log, a verdict ledger): "
                    "not a change to the app, so never counted as changed, tested or deployed; "
                    "where a file matches both, records wins over may_change"),
    },
    "evidence": {
        "wait": ("str", False, "",
                 "shell command that blocks until there is something to work on; its stdout is the "
                 "digest a cycle session starts from. Required by `run`"),
        "ready": ("list[int]", False, [0], "exit codes of `wait` that mean: evidence is here"),
        "again": ("list[int]", False, [], "exit codes of `wait` that mean: nothing yet, call again"),
        "verdict_within": ("float", False, None,
                           "hours after a change goes live by which it is judged as it stands, even if a "
                           "named metric is short of its min_n; checked whenever `wait` returns; "
                           "absent = wait as long as it takes"),
    },
    "metric": {
        "name": ("str", True, None, "unique name; a cycle's report names the metrics its change should move"),
        "command": ("str", True, None,
                    "shell command; last non-empty stdout line is {\"value\": x, \"n\": k} or a bare number"),
        "better": ("str", True, None, "\"higher\" or \"lower\""),
        "noise": ("float", False, 0.0, "a change of the value smaller than this is flat"),
        "min_n": ("int", False, 1, "samples needed since a change before it is judged on this metric"),
        "timeout": ("int", False, 600, "seconds before the command is stopped and counted as failed"),
        "stops": ("bool", False, True,
                  "true: a worse verdict on this metric stops the loop until the owner resolves it; "
                  "false: it is recorded and shown, and the loop goes on"),
    },
    "deploy": {
        "command": ("str", False, "", "shell command that puts a change live; empty = live as soon as it is made"),
        "auto": ("bool", False, False, "true: run it; false: show it and ask y/N first"),
    },
    "session": {
        "model": ("str", False, "", "model for cycle sessions, passed to ccloop; empty = ccloop's default"),
        "effort": ("str", False, "", "effort for cycle sessions, passed to ccloop; empty = ccloop's default"),
        "cutoff": ("int", False, None,
                   "ccloop relay cutoff in thousands of tokens; 0 = relay only when the context window "
                   "fills; absent = ccloop's default"),
    },
}

ARRAYS = {"metric"}


class AdapterError(Exception):
    """The adapter is missing or wrong. `problems` lists every one of them."""

    def __init__(self, path: Path, problems: list[str]):
        self.path = path
        self.problems = problems
        super().__init__(f"{path}:\n  " + "\n  ".join(problems))


@dataclass
class Metric:
    name: str
    command: str
    better: str
    noise: float = 0.0
    min_n: int = 1
    timeout: int = 600
    stops: bool = True


@dataclass
class Adapter:
    root: Path
    name: str
    prompt: str
    test: str
    may_change: list[str]
    never_touch: list[str]
    wait: str
    ready: list[int]
    again: list[int]
    metrics: list[Metric] = field(default_factory=list)
    records: list[str] = field(default_factory=list)
    verdict_within: float | None = None
    deploy: str = ""
    deploy_auto: bool = False
    model: str = ""
    effort: str = ""
    cutoff: int | None = None

    @property
    def folder(self) -> Path:
        return self.root / FOLDER

    @property
    def prompt_path(self) -> Path:
        return self.root / self.prompt

    def metric(self, name: str) -> Metric | None:
        for m in self.metrics:
            if m.name == name:
                return m
        return None


def find_root(start: Path | None = None) -> Path | None:
    """The app root: the nearest directory at or above `start` holding .ccimprove/adapter.toml."""
    here = (start or Path.cwd()).resolve()
    for folder in [here, *here.parents]:
        if (folder / FOLDER / ADAPTER).is_file():
            return folder
    return None


def type_ok(kind: str, value) -> bool:
    if kind == "str":
        return isinstance(value, str)
    if kind == "bool":
        return isinstance(value, bool)
    if kind == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "float":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "list[str]":
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    if kind == "list[int]":
        return isinstance(value, list) and all(isinstance(v, int) and not isinstance(v, bool) for v in value)
    raise ValueError(kind)


def check_table(where: str, spec: dict, table: dict, problems: list[str]) -> dict:
    """Fill defaults, and record every missing, unknown or mistyped field."""
    out = {}
    for key in table:
        if key not in spec:
            problems.append(f"{where}.{key}: unknown field (known: {', '.join(spec)})")
    for key, (kind, required, default, _) in spec.items():
        if key not in table:
            if required:
                problems.append(f"{where}.{key}: missing ({kind}, required)")
            out[key] = list(default) if isinstance(default, list) else default
            continue
        value = table[key]
        if not type_ok(kind, value):
            problems.append(f"{where}.{key}: must be {kind}, got {type(value).__name__} {value!r}")
        out[key] = value
    return out


def load(root: Path) -> Adapter:
    path = root / FOLDER / ADAPTER
    if not path.is_file():
        raise AdapterError(path, ["no adapter here; `ccimprove init` writes one"])
    try:
        data = tomllib.loads(path.read_text())
    except (tomllib.TOMLDecodeError, OSError) as exc:
        raise AdapterError(path, [f"not readable TOML: {exc}"]) from exc

    problems: list[str] = []
    for key in data:
        if key not in SCHEMA:
            problems.append(f"[{key}]: unknown section (known: {', '.join(SCHEMA)})")
    tables = {}
    for section, spec in SCHEMA.items():
        if section in ARRAYS:
            continue
        raw = data.get(section, {})
        if not isinstance(raw, dict):
            problems.append(f"[{section}]: must be a table")
            raw = {}
        tables[section] = check_table(f"[{section}]", spec, raw, problems)

    metrics = []
    raw_metrics = data.get("metric", [])
    if not isinstance(raw_metrics, list):
        problems.append("[[metric]]: must be an array of tables, written [[metric]]")
        raw_metrics = []
    seen = set()
    for i, raw in enumerate(raw_metrics, 1):
        if not isinstance(raw, dict):
            problems.append(f"[[metric]] #{i}: must be a table")
            continue
        named = isinstance(raw.get("name"), str)
        where = f"[[metric]] {raw['name']!r}" if named else f"[[metric]] #{i}"
        m = check_table(where, SCHEMA["metric"], raw, problems)
        if named:
            if m["name"] in seen:
                problems.append(f"{where}: name used twice")
            seen.add(m["name"])
        if m["better"] not in (None, "higher", "lower"):
            problems.append(f"{where}.better: must be \"higher\" or \"lower\", got {m['better']!r}")
        if isinstance(m["noise"], (int, float)) and m["noise"] < 0:
            problems.append(f"{where}.noise: must be 0 or more")
        if isinstance(m["min_n"], int) and m["min_n"] < 1:
            problems.append(f"{where}.min_n: must be 1 or more")
        if isinstance(m["timeout"], int) and m["timeout"] < 1:
            problems.append(f"{where}.timeout: must be 1 or more")
        metrics.append(m)

    change = tables["change"]
    if (isinstance(change["may_change"], list) and not change["may_change"]
            and "may_change" in data.get("change", {}) and not change["records"]):
        problems.append("[change].may_change: empty, and no records; a cycle could write nothing")
    evidence = tables["evidence"]
    if type_ok("list[int]", evidence["ready"]) and type_ok("list[int]", evidence["again"]):
        both = set(evidence["ready"]) & set(evidence["again"])
        if both:
            problems.append(f"[evidence]: exit codes in both ready and again: {sorted(both)}")
        if not evidence["ready"]:
            problems.append("[evidence].ready: empty; `wait` could never report evidence")
    within = evidence["verdict_within"]
    if type_ok("float", within) and within <= 0:
        problems.append("[evidence].verdict_within: must be more than 0 hours")
    if not metrics:
        problems.append("[[metric]]: none; at least one is needed to judge a change")
    cutoff = tables["session"]["cutoff"]
    if type_ok("int", cutoff) and cutoff < 0:
        problems.append("[session].cutoff: must be 0 or more")

    if problems:
        raise AdapterError(path, problems)

    app = tables["app"]
    deploy = tables["deploy"]
    session = tables["session"]
    return Adapter(
        root=root,
        name=app["name"],
        prompt=app["prompt"],
        test=app["test"],
        may_change=change["may_change"],
        never_touch=change["never_touch"],
        records=change["records"],
        wait=evidence["wait"],
        ready=evidence["ready"],
        again=evidence["again"],
        verdict_within=float(evidence["verdict_within"]) if evidence["verdict_within"] is not None else None,
        metrics=[Metric(name=m["name"], command=m["command"], better=m["better"], noise=float(m["noise"]),
                        min_n=m["min_n"], timeout=m["timeout"], stops=m["stops"]) for m in metrics],
        deploy=deploy["command"],
        deploy_auto=deploy["auto"],
        model=session["model"],
        effort=session["effort"],
        cutoff=session["cutoff"],
    )


def command_env(adapter: Adapter, since: str = "", cycle: int | str = "") -> dict:
    """The environment every adapter command runs with."""
    env = dict(os.environ)
    env["CCIMPROVE_ROOT"] = str(adapter.root)
    env["CCIMPROVE_SINCE"] = since
    env["CCIMPROVE_CYCLE"] = str(cycle)
    return env
