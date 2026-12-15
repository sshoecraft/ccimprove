# Getting started

## Install

Requires Python 3.9+, Claude Code, and ccenv's `ccloop` on PATH
(https://github.com/sshoecraft/ccenv).

```
pip install ccimprove                 # once published
pip install -e /src/ccimprove         # from a checkout (add --user, and
                                      # PIP_BREAK_SYSTEM_PACKAGES=1 on a
                                      # Homebrew Python, as ccenv does)
ccimprove --version
```

## 1. `ccimprove init`

In the app's root:

```
cd ~/src/myapp
ccimprove init
```

writes `.ccimprove/adapter.toml` and `.ccimprove/cycle.md`, every field
commented. It never overwrites an existing file.

## 2. Fill in the adapter

Every `CHANGE-ME`, and the rest as the app needs. The field reference is
`docs/adapter.md`; read it whole, it is short. In order:

- `[app]`: the name, the app's test command.
- `[change]`: what a cycle may edit, and what it must never touch.
- `[evidence].wait`: a command that blocks until there is something worth a
  cycle and prints a short digest. Often the app already has a watcher.
- `[[metric]]`: the numbers a change is judged on, each a command printing
  `{"value": x, "n": k}` over `$CCIMPROVE_SINCE`..now, as a rate or a ratio.
  An app usually needs a small tool of its own for these.
- `[deploy]`: how a change goes live, and whether to ask first.

Then `cycle.md`: what a session must know about this app that it cannot learn
from the evidence in one cycle (see "What belongs in the cycle rules" in
`docs/adapter.md`).

## 3. `ccimprove measure`

```
ccimprove measure
ccimprove measure --since 2026-12-14T00:00:00
```

runs every metric and prints them:

```
myapp: since 2026-12-13T16:19:31+00:00
metric                value       n  better
errors_per_hour         1.8       6  lower
```

A metric that fails shows ERROR with its output, and `measure` exits 1. Get
this clean before `run`: a cycle judged on a broken metric is wasted. Each
`measure` is also recorded in the ledger.

## 4. `ccimprove run`

```
ccimprove run                  # until Ctrl-C
ccimprove run --once           # one cycle
ccimprove run --max-cycles 5
ccimprove run --model opus --effort high
ccimprove run --cutoff 0       # ccloop relay cutoff, thousands of tokens
                               # (0 = only when the context window fills;
                               # without it, ccloop's default of 250)
```

`--model`, `--effort` and `--cutoff` override the adapter's `[session]` for
one run. To set them for every run, put them in the adapter:

```toml
[session]
model = "opus"
effort = "high"
cutoff = 0
```

In the foreground of the terminal. Each cycle it prints where it is:

```
ccimprove [myapp] cycle 4: measuring since ...
ccimprove [myapp] waiting for evidence: python3 tools/watch.py --until-fault 570
ccimprove [myapp] cycle 4: evidence in; starting the cycle session
```

then the cycle session opens in the same terminal: an interactive Claude Code
session (under ccloop) you can watch and type into. It ends by itself when its
report is accepted. ccimprove then runs the test, deploys (asking first unless
`auto = true`), waits for fresh evidence and prints the verdict:

```
ccimprove [myapp] cycle 4 judged: errors_per_hour 1.8 -> 0.6 better
```

and starts the next cycle.

**Stopping.** Ctrl-C while ccimprove is waiting or measuring stops it. Inside
the session, Ctrl-C goes to Claude Code; to end the session answer `n` at
ccloop's relaunch prompt. Nothing is lost either way: the ledger holds every
step, and the next `ccimprove run` continues from it. A change that went live
but was not yet judged is judged first.

**One loop per tree.** `run` holds `.ccimprove/run.lock`; a second `run` in
the same tree refuses. Stop any other loop that edits the tree (another
agent, another session working the same code) before starting `run`: two
loops changing one tree make every verdict meaningless.

**No terminal.** `run --headless` runs cycle sessions without one (for testing
an adapter, or a machine with nobody at it). With `[deploy].auto = false` there
is no one to ask, so changes are made and tested but not deployed.

## What a cycle session can and cannot do

It may edit only `[change].may_change`, never `never_touch` or `.ccimprove/`;
other edits are refused. It makes one change per cycle, runs the app's test,
and must send a report to end the cycle. A cause it finds outside what it may
edit goes in the report's `upstream` field. See `docs/adapter.md` for the
report format.
