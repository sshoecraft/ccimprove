# Changelog

What changed in this project, newest first. Every entry is headed with the date
and the version, `CCIMPROVE_VERSION` in `ccimprove/__init__.py` (before 0.3.0,
the `VERSION` file): patch for a fix, minor for a feature, major for a break.

## 2026-12-17 — 0.7.0 — a cycle's own records

The work: a cycle can write its own records (a review log, a verdict ledger)
without that counting as a change to the app.

Why: the first review-only app (its loop changes nothing; each cycle appends
its verdicts to a log in the tree) had every cycle recorded `no-change` with
files changed, which left it unresolved and stopped `run` after each one, so
the owner had to answer at the terminal every cycle. macOS AppleDouble files
(`._name`), written beside the log on a network share, counted as changed
files too.

- ccimprove/adapter.py: `[change].records` (globs, default `[]`).
  `may_change` may be `[]` when `records` is not.
- ccimprove/scope.py: the scope hook allows edits to records as it does to
  `may_change`; `never_touch` and `.ccimprove/` still win.
- ccimprove/changes.py: records are watched with `may_change` and kept out of
  `files_changed` and `files_unreported`; the cycle entry lists them in
  `records_written`. A file matching both is a record. AppleDouble files are
  never counted.
- ccimprove/report.py: a report whose `files` lists a record is refused, so
  records alone never reach the test or the deploy.
- ccimprove/loop.py: the task names the records; `run` prints the records
  written; the next session is told which records the last cycle wrote.
- ccimprove/prompts/cycle.md, templates/adapter.toml, docs/adapter.md,
  docs/design.md, docs/getting-started.md, README.md: records.
- tests: the field, the hook, the report refusal, two review-only cycles
  writing records (and an AppleDouble file) running on unresolved-free, and
  records winning over `may_change`.

## 2026-12-15 — 0.6.0 — verdicts on few samples

The work: an app with few samples a day can run the loop without it stalling
on a slow metric or stopping on every single-sample verdict.

Why: the first such app, a trader judged per closed trade, had its first
cycle waiting days for a metric's 15 positions, with no way out but editing
the ledger. Under 0.5.0 its next verdict, on one trade, would have counted as
a regression and stopped a loop that runs with nobody there to resolve it.
And verification dropped every evidence digest but the last, so trades that
closed while a change was being judged never reached the next cycle.

- ccimprove/adapter.py: `[[metric]].stops` (default true): false records a
  worse verdict without stopping the loop. `[evidence].verdict_within`
  (hours, absent = no limit): a change is judged as it stands once it runs
  out.
- ccimprove/loop.py: verification honours `verdict_within`, checked before and
  after each `wait`; a change already past it at start is judged without
  waiting. The verdict entry records `stopping` (the regressions that stop the
  loop) and `expired`. Every digest returned during verification is kept and
  handed to the next cycle together.
- ccimprove/evidence.py: `wait` takes a deadline, checked between calls.
- ccimprove/ledger.py: only `stopping` regressions leave a change unresolved;
  verdicts written before 0.6.0 count every regression, as they did.
- ccimprove/prompts/cycle.md, ccimprove/report.py, templates/adapter.toml,
  docs/adapter.md, docs/design.md, docs/getting-started.md, README.md: the two
  settings.
- tests: both settings, a limit already passed at start, one running out
  during the wait, and every digest reaching the next cycle.

## 2026-12-15 — 0.5.0 — how a change is judged and what follows it

The work: a cycle session no longer chooses what judges its change, and no
cycle builds on a change that was not cleanly judged.

Why: only the metrics a report named were measured after a change, so a change
that improved one metric by breaking another was recorded as better. A change
that failed its test or was not deployed stayed in the tree and the loop went
on, so the next change landed on top of it and neither could be judged. The
report's file list was taken on trust. And each session saw only the last
cycle, so it could retry a hypothesis an earlier cycle had disproved.

- ccimprove/loop.py: after a change goes live, every metric is measured and
  judged; verification still waits only for the named metrics' `min_n`, and
  an unnamed one short of its `min_n` is `too-few`. The verdict entry holds
  the cycle's `outcome` (improved, regressed, inconclusive, flat), `named` and
  `regressions`. `run` stops on an unresolved change (test failed; deploy
  declined, waiting or failed; regressed; files changed with no report of a
  change) and, at the next start, asks whether it has been resolved before
  any new cycle.
- ccimprove/metrics.py: `outcome`.
- ccimprove/ledger.py: `resolved` entries; `unresolved`.
- ccimprove/changes.py (new): the files a session may change, by size and
  modification time, before and after the session; `files_changed` and
  `files_unreported` in the cycle's ledger entry. No git.
- ccimprove/prompts/cycle.md: search the ledger's earlier cycles before
  choosing a hypothesis; every metric is judged; the file check; what stops
  the loop.
- ccimprove/report.py: the `files` and `metrics` field descriptions.
- docs/adapter.md: verdicts and outcomes, "What a cycle actually changed",
  "Unresolved changes"; docs/design.md: the principles, decisions and open
  items (statistics; unattended operation); docs/getting-started.md, README.md.
- tests/test_loop.py: unnamed regressions, unnamed metrics short of `min_n`,
  the stop and resolve prompt, headless refusal, a failed test stopping the
  loop, the file check, and the snapshot.

## 2026-12-15 — 0.4.1 — the docs: a cycle that changes nothing

The work: the docs say that a cycle may end with no change, and what happens
then.

Why: only the session's own prompt said it. The README, design and adapter
docs described every cycle as making one change, so a reader of the docs alone
(a reviewer, or an app's session writing its adapter) could not tell that
doing nothing is a valid, recorded outcome.

- README.md, docs/design.md ("No change is a result"), docs/adapter.md (the
  cycle steps and the report's `"changed": false`), docs/getting-started.md
  (what `run` prints for it).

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
