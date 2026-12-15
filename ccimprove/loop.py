"""`ccimprove run`: the loop, in the foreground of a terminal.

Each cycle: measure → wait for evidence → one cycle session → the app's test →
deploy → wait for fresh evidence and judge the change → record → again. A change
still waiting for its verdict when `run` starts (it was stopped, or crashed) is
judged first. All state is in the ledger, so Ctrl-C at any point loses nothing
but the step in progress.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from importlib import resources

from . import deploy as deploying
from . import evidence, metrics, report, session
from .adapter import Adapter, command_env
from .ledger import AWAITING, Ledger, Lock, now

FIRST_WINDOW = timedelta(hours=24)
DIGEST_HEAD = 600


def since_default(ledger: Ledger) -> str:
    return ledger.last_live() or (datetime.now(timezone.utc) - FIRST_WINDOW).isoformat(timespec="seconds")


def readings_dict(readings: list[metrics.Reading]) -> dict:
    return {r.name: r.as_dict() for r in readings}


def report_shape() -> str:
    lines = []
    for key, (kind, need_changed, need_unchanged, what) in report.FIELDS.items():
        need = ("always" if need_changed and need_unchanged
                else "when changed is true" if need_changed else "optional")
        lines.append(f"- `{key}` ({kind}, {need}): {what}")
    return "\n".join(lines)


def last_cycle_text(ledger: Ledger) -> str:
    last = ledger.last_cycle()
    if not last:
        return "None: this is the first cycle."
    rep = last.get("report") or {}
    text = [f"Cycle {last.get('cycle')}: {last.get('status')}."]
    if rep.get("cause"):
        text.append(f"Cause: {rep['cause']}")
    if rep.get("change"):
        text.append(f"Change: {rep['change']}")
    if rep.get("next"):
        text.append(f"Next, as it left it: {rep['next']}")
    v = ledger.verdict(last.get("cycle"))
    if v:
        text.append("Verdict: " + ", ".join(f"{k} {x}" for k, x in (v.get("verdicts") or {}).items()))
    return "\n".join(text)


def build_task(adapter: Adapter, ledger: Ledger, cycle: int, since: str,
               before: list[metrics.Reading], digest: str) -> str:
    discipline = resources.files("ccimprove").joinpath("prompts/cycle.md").read_text()
    app_rules = adapter.prompt_path.read_text()
    may = ", ".join(adapter.may_change)
    never = ", ".join(adapter.never_touch) or "(nothing listed)"
    example = json.dumps({"changed": True, "cause": "...", "change": "...", "files": ["..."],
                          "tests": "...", "metrics": [adapter.metrics[0].name], "next": "..."}, indent=2)
    return f"""# ccimprove cycle {cycle}: {adapter.name}

{discipline}
## This app

- may change: {may}
- never touch: {never}
- the app's test: {adapter.test or "(none in the adapter)"}
- metrics: {", ".join(f"{m.name} ({m.better} is better)" for m in adapter.metrics)}

## The app's own rules

{app_rules}

## The report

Send it as one JSON object on stdin:

```
ccimprove report <<'EOF'
{example}
EOF
```

Fields:
{report_shape()}

If it is refused, it prints every problem: fix them and send it again.

## The last cycle

{last_cycle_text(ledger)}

## Metrics now (since {since})

```
{metrics.table(before, adapter)}
```

## The evidence

```
{digest}
```
"""


class Runner:
    def __init__(self, adapter: Adapter, headless: bool = False, once: bool = False,
                 max_cycles: int = 0, model: str = "", effort: str = "", cutoff: int | None = None,
                 say: Callable[[str], None] = print, ask: Callable[[str], str] = input,
                 start_session: Callable[..., session.Run] = session.start,
                 interactive: bool | None = None):
        self.adapter = adapter
        self.ledger = Ledger(adapter.folder)
        self.headless = headless
        self.once = once
        self.max_cycles = max_cycles
        self.model = model
        self.effort = effort
        self.cutoff = cutoff
        self.say = say
        self.ask = ask
        self.start_session = start_session
        self.interactive = (not headless and sys.stdin.isatty()) if interactive is None else interactive

    def line(self, text: str) -> None:
        self.say(f"ccimprove [{self.adapter.name}] {text}")

    def wait(self, cycle: int, since: str) -> str:
        self.line(f"waiting for evidence: {self.adapter.wait}")
        return evidence.wait(self.adapter, command_env(self.adapter, since, cycle), say=self.line,
                             outage=self.ledger.append)

    def measure(self, cycle: int, since: str, names: list[str] | None = None) -> list[metrics.Reading]:
        readings = metrics.measure(self.adapter, command_env(self.adapter, since, cycle), names)
        self.ledger.append({"kind": "measure", "cycle": cycle, "since": since,
                            "metrics": readings_dict(readings)})
        return readings

    def verify(self, entry: dict) -> str:
        """Wait and re-measure until every metric the change named has min_n samples
        since it went live; record the verdicts. Returns the last digest, which is
        fresh evidence for the next cycle."""
        cycle = entry["cycle"]
        since = entry["deploy"]["at"]
        names = entry["report"]["metrics"]
        before = {k: metrics.Reading.from_dict(k, v) for k, v in (entry.get("before") or {}).items()}
        while True:
            digest = self.wait(cycle, since)
            after = self.measure(cycle, since, names)
            short = [r for r in after
                     if not r.error and r.n < self.adapter.metric(r.name).min_n]
            if short:
                self.line("judging cycle %d needs more evidence: %s" % (cycle, ", ".join(
                    f"{r.name} {r.n}/{self.adapter.metric(r.name).min_n}" for r in short)))
                continue
            verdicts = {r.name: metrics.verdict(self.adapter.metric(r.name), before.get(r.name), r)
                        for r in after}
            self.ledger.append({"kind": "verdict", "cycle": cycle, "since": since,
                                "after": readings_dict(after), "verdicts": verdicts})
            parts = []
            for r in after:
                b = before.get(r.name)
                was = f"{b.value:.4g}" if b and not b.error else "?"
                is_now = f"{r.value:.4g}" if not r.error else "error"
                parts.append(f"{r.name} {was} -> {is_now} {verdicts[r.name]}")
            self.line(f"cycle {cycle} judged: " + "; ".join(parts))
            return digest

    def cycle(self, digest: str | None) -> tuple[str, str | None]:
        """One cycle. Returns (status, digest for the next cycle or None)."""
        n = self.ledger.next_cycle()
        since = since_default(self.ledger)
        self.line(f"cycle {n}: measuring since {since}")
        before = self.measure(n, since)
        self.say(metrics.table(before, self.adapter))
        if digest is None:
            digest = self.wait(n, since)
        self.line(f"cycle {n}: evidence in; starting the cycle session")
        task = build_task(self.adapter, self.ledger, n, since, before, digest)
        run = self.start_session(self.adapter, n, since, task, headless=self.headless,
                                 model=self.model, effort=self.effort, cutoff=self.cutoff)
        entry = {"kind": "cycle", "cycle": n, "run": run.folder.name if run.folder else None,
                 "evidence": digest[:DIGEST_HEAD], "before": readings_dict(before)}
        rep = report.load_report(self.adapter.root, n)
        if rep is None:
            entry["status"] = "stopped" if run.stopped_by_user else "no-report"
            entry["ccloop_exit"] = run.returncode
            self.ledger.append(entry)
            self.line(f"cycle {n}: the session ended (ccloop exit {run.returncode}) without an accepted report")
            return entry["status"], None
        entry["report"] = rep
        if not rep.get("changed"):
            entry["status"] = "no-change"
            self.ledger.append(entry)
            self.line(f"cycle {n}: no change. {rep.get('cause', '')}")
            return "no-change", None
        env = command_env(self.adapter, since, n)
        self.line(f"cycle {n}: changed {', '.join(rep.get('files', []))}")
        log = report.report_path(self.adapter.root, n).parent / "test.log"
        if self.adapter.test:
            self.line(f"cycle {n}: running the app's test to check the report's claim (output: {log})")
        entry["tests"] = deploying.test(self.adapter, env, log, say=self.line)
        if entry["tests"]["status"] == "failed":
            entry["status"] = "tests-failed"
            self.ledger.append(entry)
            self.line(f"cycle {n}: the change is left in the tree, not deployed")
            return "tests-failed", None
        if entry["tests"]["status"] == "passed":
            self.line(f"cycle {n}: the app's test passed ({entry['tests']['seconds']}s)")
        entry["deploy"] = deploying.deploy(self.adapter, env, self.interactive, ask=self.ask, say=self.line)
        live = entry["deploy"]["status"] in ("live", "deployed")
        entry["status"] = AWAITING if live else "deploy-" + entry["deploy"]["status"]
        self.ledger.append(entry)
        if not live:
            self.line(f"cycle {n}: not deployed ({entry['deploy']['status']}); the change is left in the tree")
            return entry["status"], None
        self.line(f"cycle {n}: live at {entry['deploy']['at']}; judging it on fresh evidence")
        return AWAITING, self.verify(entry)

    def run(self) -> int:
        if not self.adapter.wait:
            self.line("[evidence].wait is empty: `run` needs a command that waits for evidence")
            return 2
        if not self.adapter.prompt_path.is_file():
            self.line(f"no cycle prompt at {self.adapter.prompt_path} ([app].prompt)")
            return 2
        if not self.headless and not self.interactive:
            self.line("no terminal: `ccimprove run` is interactive. Use --headless to run without one.")
            return 2
        session.ccloop()
        lock = Lock(self.adapter.folder)
        lock.acquire()
        try:
            digest = None
            pending = self.ledger.pending()
            if pending:
                self.line(f"cycle {pending['cycle']}'s change is live and not yet judged; judging it first")
                digest = self.verify(pending)
            done = 0
            while True:
                status, digest = self.cycle(digest)
                done += 1
                if status in ("stopped", "no-report"):
                    return 130 if status == "stopped" else 1
                if self.once or (self.max_cycles and done >= self.max_cycles):
                    return 0
        finally:
            lock.release()
