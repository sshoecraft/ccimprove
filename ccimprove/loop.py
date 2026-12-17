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
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from importlib import resources

from . import changes, evidence, metrics, report, session
from . import deploy as deploying
from .adapter import Adapter, command_env
from .ledger import AWAITING, Ledger, Lock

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
    if last.get("files_changed"):
        text.append("Files that changed during it: " + ", ".join(last["files_changed"]))
    if last.get("records_written"):
        text.append("Records it wrote: " + ", ".join(last["records_written"]))
    v = ledger.verdict(last.get("cycle"))
    if v:
        head = f"Verdict: {v['outcome']}: " if v.get("outcome") else "Verdict: "
        text.append(head + ", ".join(f"{k} {x}" for k, x in (v.get("verdicts") or {}).items()))
    resolved = [e for e in ledger.entries() if e.get("kind") == "resolved" and e.get("cycle") == last.get("cycle")]
    if resolved:
        text.append(f"The owner has since resolved it ({resolved[-1].get('reason', '')}): check the tree "
                    "for whether the change was kept, fixed or reverted before building on it.")
    return "\n".join(text)


def build_task(adapter: Adapter, ledger: Ledger, cycle: int, since: str,
               before: list[metrics.Reading], digest: str) -> str:
    discipline = resources.files("ccimprove").joinpath("prompts/cycle.md").read_text()
    app_rules = adapter.prompt_path.read_text()
    may = ", ".join(adapter.may_change) or "(nothing listed)"
    never = ", ".join(adapter.never_touch) or "(nothing listed)"
    records = ", ".join(adapter.records) or "(nothing listed)"
    example = json.dumps({"changed": True, "cause": "...", "change": "...", "files": ["..."],
                          "tests": "...", "metrics": [adapter.metrics[0].name], "next": "..."}, indent=2)
    return f"""# ccimprove cycle {cycle}: {adapter.name}

{discipline}
## This app

- may change: {may}
- records (yours to write; not a change): {records}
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

Every earlier cycle: `{ledger.path}` (step 2).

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

    def wait(self, cycle: int, since: str, until: float | None = None) -> str | None:
        self.line(f"waiting for evidence: {self.adapter.wait}")
        return evidence.wait(self.adapter, command_env(self.adapter, since, cycle), say=self.line,
                             outage=self.ledger.append, until=until)

    def measure(self, cycle: int, since: str, names: list[str] | None = None) -> list[metrics.Reading]:
        readings = metrics.measure(self.adapter, command_env(self.adapter, since, cycle), names)
        self.ledger.append({"kind": "measure", "cycle": cycle, "since": since,
                            "metrics": readings_dict(readings)})
        return readings

    def deadline(self, live_at: str) -> float | None:
        """Epoch seconds by which a change that went live at `live_at` is judged
        as it stands ([evidence].verdict_within), or None: wait as long as it takes."""
        if self.adapter.verdict_within is None:
            return None
        return datetime.fromisoformat(live_at).timestamp() + self.adapter.verdict_within * 3600

    def verify(self, entry: dict) -> tuple[str, str | None]:
        """Wait and re-measure every metric until each one the change named has
        min_n samples since it went live, or until [evidence].verdict_within runs
        out; then judge every metric, named or not, and record the verdicts and
        the cycle's outcome. A metric the change did not name is judged too,
        because the session does not choose what judges its change; one still
        short of its min_n is `too-few`, not a verdict.

        Every digest the wait returns meanwhile is kept: it is evidence the next
        cycle has not seen. Returns (outcome, those digests together, or None)."""
        cycle = entry["cycle"]
        since = entry["deploy"]["at"]
        named = [n for n in entry["report"]["metrics"] if self.adapter.metric(n)]
        before = {k: metrics.Reading.from_dict(k, v) for k, v in (entry.get("before") or {}).items()}
        until = self.deadline(since)
        digests: list[str] = []
        while True:
            expired = until is not None and time.time() >= until
            if not expired:
                digest = self.wait(cycle, since, until=until)
                if digest is not None:
                    digests.append(digest)
                expired = until is not None and time.time() >= until
            after = [r for r in self.measure(cycle, since) if self.adapter.metric(r.name)]
            short = [r for r in after
                     if r.name in named and not r.error and r.n < self.adapter.metric(r.name).min_n]
            if short and not expired:
                self.line("judging cycle %d needs more evidence: %s" % (cycle, ", ".join(
                    f"{r.name} {r.n}/{self.adapter.metric(r.name).min_n}" for r in short)))
                continue
            if short:
                self.line(f"cycle {cycle}: [evidence].verdict_within ({self.adapter.verdict_within:g}h) "
                          "has run out; judging it as it stands")
            verdicts = {r.name: metrics.verdict(self.adapter.metric(r.name), before.get(r.name), r)
                        for r in after}
            result = metrics.outcome(verdicts, named)
            regressions = [k for k, v in verdicts.items() if v == "worse"]
            stopping = [k for k in regressions if self.adapter.metric(k).stops]
            record = {"kind": "verdict", "cycle": cycle, "since": since, "named": named,
                      "after": readings_dict(after), "verdicts": verdicts,
                      "outcome": result, "regressions": regressions, "stopping": stopping}
            if short:
                record["expired"] = self.adapter.verdict_within
            self.ledger.append(record)
            parts = {True: [], False: []}
            for r in after:
                b = before.get(r.name)
                was = f"{b.value:.4g}" if b and not b.error else "?"
                is_now = f"{r.value:.4g}" if not r.error else "error"
                parts[r.name in named].append(f"{r.name} {was} -> {is_now} {verdicts[r.name]}")
            text = f"cycle {cycle} judged {result}: " + "; ".join(parts[True])
            if parts[False]:
                text += "; not named: " + "; ".join(parts[False])
            self.line(text)
            if regressions and not stopping:
                self.line(f"cycle {cycle}: worse on {', '.join(regressions)}, which the adapter sets "
                          "not to stop the loop (stops = false); recorded, going on")
            return result, (evidence.tail("\n\n".join(digests)) if digests else None)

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
        files_before = changes.snapshot(self.adapter)
        run = self.start_session(self.adapter, n, since, task, headless=self.headless,
                                 model=self.model, effort=self.effort, cutoff=self.cutoff)
        actual = changes.changed(files_before, changes.snapshot(self.adapter))
        entry = {"kind": "cycle", "cycle": n, "run": run.folder.name if run.folder else None,
                 "evidence": digest[:DIGEST_HEAD], "before": readings_dict(before)}
        rep = report.load_report(self.adapter.root, n)
        reported = rep.get("files") or [] if rep and rep.get("changed") else []
        entry.update(changes.compare(actual, reported, self.adapter.root, self.adapter.records))
        if rep is None:
            entry["status"] = "stopped" if run.stopped_by_user else "no-report"
            entry["ccloop_exit"] = run.returncode
            self.ledger.append(entry)
            self.line(f"cycle {n}: the session ended (ccloop exit {run.returncode}) without an accepted report")
            self.say_files(n, entry)
            return entry["status"], None
        entry["report"] = rep
        if not rep.get("changed"):
            entry["status"] = "no-change"
            self.ledger.append(entry)
            self.line(f"cycle {n}: no change. {rep.get('cause', '')}")
            self.say_files(n, entry)
            return "no-change", None
        env = command_env(self.adapter, since, n)
        self.line(f"cycle {n}: changed {', '.join(rep.get('files', []))}")
        self.say_files(n, entry)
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
        result, digest = self.verify(entry)
        return result, digest

    def say_files(self, n: int, entry: dict) -> None:
        """Name the records the session wrote, and files that changed during it
        but are not in its report."""
        if entry.get("records_written"):
            self.line(f"cycle {n}: records written: " + ", ".join(entry["records_written"]))
        if entry.get("files_unreported"):
            self.line(f"cycle {n}: files changed during the session that the report does not list: "
                      + ", ".join(entry["files_unreported"]))

    def stop_unresolved(self, entry: dict, reason: str) -> None:
        self.line(f"cycle {entry.get('cycle')} is unresolved: {reason}")
        self.line("stopping: no cycle starts on top of an unresolved change. Revert it, fix it or "
                  "keep it, then `ccimprove run` asks whether it is resolved.")

    def resolve(self) -> bool:
        """At start: if the newest cycle left its change unresolved, ask the owner
        whether it has been dealt with. True: go on. False: stop."""
        open_item = self.ledger.unresolved()
        if not open_item:
            return True
        entry, reason = open_item
        n = entry.get("cycle")
        self.line(f"cycle {n} left its change unresolved: {reason}")
        rep = entry.get("report") or {}
        if rep.get("change"):
            self.line(f"cycle {n}'s change: {rep['change']}")
        if not self.interactive:
            self.line("no terminal to ask on: resolve it, then run `ccimprove run` in a terminal once")
            return False
        answer = self.ask(f"Has cycle {n}'s change been reverted, fixed or kept on purpose? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            self.line("stopping: deal with it first, then run `ccimprove run` again")
            return False
        self.ledger.append({"kind": "resolved", "cycle": n, "reason": reason})
        return True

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
                result, digest = self.verify(pending)
                open_item = self.ledger.unresolved()
                if open_item and open_item[0].get("cycle") == pending["cycle"]:
                    self.stop_unresolved(*open_item)
                    return 1
            if not self.resolve():
                return 1
            done = 0
            while True:
                status, digest = self.cycle(digest)
                done += 1
                open_item = self.ledger.unresolved()
                if open_item:
                    self.stop_unresolved(*open_item)
                    return 130 if status == "stopped" else 1
                if status in ("stopped", "no-report"):
                    return 130 if status == "stopped" else 1
                if self.once or (self.max_cycles and done >= self.max_cycles):
                    return 0
        finally:
            lock.release()
