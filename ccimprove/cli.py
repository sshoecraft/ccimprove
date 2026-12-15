"""The `ccimprove` command."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path

from . import CCIMPROVE_VERSION, metrics, report, scope
from .adapter import ADAPTER, FOLDER, AdapterError, command_env, find_root, load
from .ledger import Ledger, LockHeld
from .loop import Runner, since_default
from .session import SessionError


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ccimprove", description=__doc__.strip() + " "
                                "An app adopts it with an adapter in .ccimprove/adapter.toml.")
    p.add_argument("--version", action="version", version=f"ccimprove {CCIMPROVE_VERSION}")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="write .ccimprove/adapter.toml and .ccimprove/cycle.md templates here")

    m = sub.add_parser("measure", help="run the adapter's metrics and print them")
    m.add_argument("--since", help="ISO-8601 start of the window (default: since the last change went "
                                   "live, else the last 24 hours)")

    r = sub.add_parser("run", help="the improvement loop, interactive in this terminal")
    r.add_argument("--once", action="store_true", help="stop after one cycle")
    r.add_argument("--max-cycles", type=int, default=0, help="stop after N cycles (0 = never)")
    r.add_argument("--headless", action="store_true",
                   help="run cycle sessions headless, with no terminal (deploys with auto = false wait)")
    r.add_argument("--model", default="",
                   help="model for cycle sessions (passed to ccloop); overrides [session].model")
    r.add_argument("--effort", default="",
                   help="effort for cycle sessions (passed to ccloop); overrides [session].effort")
    r.add_argument("--cutoff", type=int, default=None,
                   help="ccloop relay cutoff, thousands of tokens; overrides [session].cutoff")

    sub.add_parser("report", help="end a cycle: the cycle session sends its report as JSON on stdin")

    h = sub.add_parser("hook", help="Claude Code hooks ccimprove registers for a cycle session")
    h.add_argument("which", choices=["scope"])
    return p


def adapter_here():
    root = find_root()
    if root is None:
        print(f"ccimprove: no {FOLDER}/{ADAPTER} here or above; `ccimprove init` writes one", file=sys.stderr)
        sys.exit(2)
    try:
        return load(root)
    except AdapterError as exc:
        print(f"ccimprove: the adapter is not usable:\n{exc}", file=sys.stderr)
        sys.exit(2)


def cmd_init() -> int:
    folder = Path.cwd() / FOLDER
    targets = {folder / ADAPTER: "adapter.toml", folder / "cycle.md": "cycle.md"}
    existing = [str(t) for t in targets if t.exists()]
    if existing:
        print(f"ccimprove init: already there, not overwritten: {', '.join(existing)}", file=sys.stderr)
        return 1
    folder.mkdir(exist_ok=True)
    for target, name in targets.items():
        target.write_text(resources.files("ccimprove").joinpath(f"templates/{name}").read_text())
        print(f"wrote {target}")
    print("Fill in the adapter (every CHANGE-ME), write the app's rules in cycle.md, "
          "then `ccimprove measure`.")
    return 0


def cmd_measure(since: str | None) -> int:
    adapter = adapter_here()
    ledger = Ledger(adapter.folder)
    if since:
        try:
            moment = datetime.fromisoformat(since.replace("Z", "+00:00"))
        except ValueError:
            print(f"ccimprove measure: --since {since!r} is not an ISO-8601 time", file=sys.stderr)
            return 2
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        since = moment.astimezone(timezone.utc).isoformat(timespec="seconds")
    else:
        since = since_default(ledger)
    readings = metrics.measure(adapter, command_env(adapter, since))
    ledger.append({"kind": "measure", "cycle": None, "since": since,
                   "metrics": {r.name: r.as_dict() for r in readings}})
    print(f"{adapter.name}: since {since}")
    print(metrics.table(readings, adapter))
    return 1 if any(r.error for r in readings) else 0


def cmd_run(args) -> int:
    adapter = adapter_here()
    cutoff = args.cutoff if args.cutoff is not None else adapter.cutoff
    runner = Runner(adapter, headless=args.headless, once=args.once, max_cycles=args.max_cycles,
                    model=args.model or adapter.model, effort=args.effort or adapter.effort, cutoff=cutoff)
    try:
        return runner.run()
    except (LockHeld, SessionError) as exc:
        print(f"ccimprove run: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nccimprove run: stopped. The ledger keeps everything; `ccimprove run` continues from it.")
        return 130


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "init":
        return cmd_init()
    if args.command == "measure":
        return cmd_measure(args.since)
    if args.command == "run":
        return cmd_run(args)
    if args.command == "report":
        return report.main()
    if args.command == "hook":
        return scope.hook()
    return 2


if __name__ == "__main__":
    sys.exit(main())
