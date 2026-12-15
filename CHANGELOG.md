# Changelog

What changed in this project, newest first. Every entry is headed with the date
and the version, `CCIMPROVE_VERSION` in `ccimprove/__init__.py` (before 0.3.0,
the `VERSION` file): patch for a fix, minor for a feature, major for a break.

## 2026-12-15 — 0.4.0 — session settings in the adapter

The work: an app sets how its cycle sessions run (model, effort, ccloop's
relay cutoff) in its adapter, instead of on every `ccimprove run`.

Why: the settings were only `run` flags, so a run started without
`--cutoff` fell back to ccloop's 250k-token default and relayed a cycle
session well short of its context window.

- ccimprove/adapter.py: `[session]` with `model`, `effort`, `cutoff`
  (integer ≥ 0, absent = ccloop's default).
- ccimprove/cli.py: `run --model/--effort/--cutoff` override the adapter's
  `[session]` for that run.
- templates/adapter.toml, docs/adapter.md, docs/getting-started.md: the
  section and its fields.
- tests/test_adapter.py: the fields load, a negative cutoff is refused, and
  flags win over the adapter.

## 2026-12-14 — 0.3.0 — init, measure and run

The work: ccimprove as a command an app adopts. An app writes an adapter in
its own tree (`.ccimprove/adapter.toml`), proves its metrics with
`ccimprove measure`, and improves itself with `ccimprove run`, interactive in a
terminal.

Why: the design said what the loop is; nothing ran it. Every app that adopts it
writes its own adapter from these docs, so the adapter format, the report a
cycle sends and the measurements are the contract and are documented as such.

- pyproject.toml: the `ccimprove` command; the version is `CCIMPROVE_VERSION`
  in `ccimprove/__init__.py` (VERSION file removed: one source).
- ccimprove/: `init` (adapter and cycle templates), `measure` (the adapter's
  metrics, recorded in `.ccimprove/ledger.jsonl`), `run` (measure, wait for
  evidence, one interactive ccloop cycle session confined to `may_change`, the
  app's test, deploy, verify on fresh evidence, record), `report` (what a cycle
  session sends to end its cycle), `hook scope` (the edit guard).
- docs/adapter.md, docs/getting-started.md: the contract and the walk-through.
- docs/design.md: adapters live in each app and are written by it; the runner
  is `ccimprove run`; nothing specific to any app.
- tests/: the adapter, metrics, evidence wait, scope hook, report, ledger,
  init, and the loop's control flow.
- The app's test, run after each report, writes to
  `.ccimprove/cycles/<n>/test.log` and prints one line (the last 20 lines on a
  failure). Why: an app's first real cycle printed its whole test sweep, about
  280 lines, into the terminal right after the session had run the same sweep.
- Anything specific to the apps it was developed with moved out of the
  repository (`CLAUDE.local.md`, `local/`, gitignored): ccimprove is public.

## 2026-12-14 — 0.2.0 — the measurement tools

The work: the founding research's one-off extraction scripts, rewritten as
reusable read-only tools before the scratchpad they lived in was cleared.

Why: the same measurements are what every cycle needs to read again, and the
originals hardcoded one instance, one file or one date.

- tools/transcripts.py: sessions, dump, humans, tools (`--match` for e.g.
  memory calls), synthetic, over any Claude Code transcript or directory of
  them.
- CLAUDE.md: parts, invariants with their reasons, tensions, routing, and the
  awareness marker; `.claude/awareness/structural-map.md` and the
  `/project:*` awareness commands.

## 2026-12-14 — 0.1.0 — the project

The work: a home for the continuous improvement loop, separate from ccenv and
from each app it improves.

Why: research across several apps found the same gaps in all of them (nothing
measuring results in a form the loop uses, lessons not tied to outcomes, no way
to judge a change against noise, infrastructure noise mixed into results).
ccenv is installed into every Claude Code session, so an engine there would
reach every agent unasked; a copy per app would pay again for lessons the first
app's loop had already paid for.

- README.md, LICENSE (MIT), .gitignore, VERSION.
- docs/design.md: what the loop is and is not, what it builds on, why a project
  of its own, the cycle and the lessons it carries, what each app supplies, the
  gaps it must close, what is decided and what is open.
- CLAUDE.md: orientation for sessions working here.
- .ccmemory/: the project's memory.
