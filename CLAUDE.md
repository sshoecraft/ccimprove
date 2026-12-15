# ccimprove

Continuous improvement for an app, run by Claude Code: `ccimprove run`
measures the app, waits for evidence, runs one Claude Code session that proves
a cause and makes one change, tests, deploys, judges the change on fresh
evidence, records, and repeats. Design: `docs/design.md`. Read it before
proposing anything.

This repository is public. Nothing specific to any app that uses it, or to
the machine it is developed on, goes in a tracked file: that belongs in
`CLAUDE.local.md` and `local/`, both gitignored.

## Working on ccimprove

- An app adopts ccimprove by writing its own adapter from `docs/adapter.md`
  and `docs/getting-started.md`. Sessions here never write into an app's tree;
  a gap an app hits is a defect in ccimprove's docs or code, fixed here.
- Verify ccimprove on a scratch app in the session scratchpad.

## Parts

| part | where | what |
|---|---|---|
| design | `docs/design.md` | what the loop is, why it is shaped this way, what is decided and open |
| the contract | `docs/adapter.md`, `docs/getting-started.md` | what apps implement against: change them with the code, never after |
| the command | `ccimprove/` | `cli` (init, measure, run, report, hook), `adapter` (SCHEMA, load), `loop` (the cycle), `session` (ccloop launch), `scope` (edit hook), `changes` (what a session actually changed), `report`, `metrics`, `evidence`, `deploy`, `ledger`; `prompts/cycle.md` is every session's cycle discipline |
| transcript reader | `tools/transcripts.py` | session inventory, dumps, what people typed, tool use, synthetic errors, from Claude Code `*.jsonl` |

Install: `PIP_BREAK_SYSTEM_PACKAGES=1 python3 -m pip install --user -e .`
(Homebrew Python refuses a plain `pip install`). Tests:
`python3 -m pytest -q tests`.

## Invariants

1. **ccimprove acts on an app only through the app's own adapter commands**
   (wait, metrics, test, deploy) and a cycle session confined to its
   `may_change`. It never writes into an app's tree itself.
2. **The loop never writes into an agent's own learning** (its memory, its
   notes, its prompt). An app whose product is an agent has two loops: the
   agent learning, and this one improving the system around it. This one only
   reads the other as evidence.
3. **ccenv is depended on, never changed.** ccloop and its hooks are used as
   they are.
4. **Outputs stay small: count and filter, block on evidence, never stream it.**
   A session that streamed a running system's events into its own context died
   on "Prompt is too long" mid-diagnosis and left the system unattended.
5. **A result is read with its outages beside it**, not pooled with them.

## Tensions

- **Small samples.** Some apps give evidence in minutes, others a few samples
  a day. `min_n` per metric covers part of it (design, Open 1).
- **The contract has two copies.** `adapter.SCHEMA`/`report.FIELDS` in code
  and `docs/adapter.md` in prose; apps build from the prose, so a field changed
  in one is changed in the other in the same edit.

## Routing

| task | read first |
|---|---|
| anything proposed for the loop | `docs/design.md` |
| the adapter, the report, what an app supplies | `docs/adapter.md`, then `ccimprove/adapter.py`, `ccimprove/report.py` |
| the loop itself | `ccimprove/loop.py`; the session launch follows ccenv's `ccdirector/src/ccdirector/session.py` |
| reading sessions, owner corrections, outages | `tools/transcripts.py` docstring |
| who calls what | `.claude/awareness/structural-map.md` |

## [AWARENESS]

This project uses the three-layer awareness system, at its smallest: one
package and one tool, so this file and `docs/adapter.md` replace subsystem
docs until it grows.

- **Last updated**: 2026-12-15
- **Subsystem docs**: none (the package is one subsystem; `docs/adapter.md` is its doc)
- **Structural map**: 2026-12-15
- **Bootstrap version**: 1.0

Docs location: `.claude/awareness/`
Refresh map: `/project:refresh-map`
Full update: `/project:update-awareness`
