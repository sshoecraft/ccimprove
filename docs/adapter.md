# The adapter

An app adopts ccimprove by writing one file in its own tree,
`.ccimprove/adapter.toml`, plus the cycle rules it points to
(`.ccimprove/cycle.md` by default). `ccimprove init` writes both as templates.
The app writes them; ccimprove only reads them. Everything ccimprove does to
an app goes through this file.

One adapter per app. An app that builds on a shared base project (two apps on
one common library, say) has its own adapter; the base has none. Whether a
cycle may change the base is the app's choice, made by listing the base's
paths in `[change].may_change`.

## What ccimprove does, and what the app supplies

`ccimprove run` repeats one cycle:

1. measure the app's metrics;
2. wait for evidence (the app's `wait` command);
3. start one Claude Code session (ccloop, interactive in the terminal) that
   reads the evidence and the earlier cycles in the ledger, proves a cause,
   makes one change, runs the app's test and sends a report. If it proves no
   cause it changes nothing and its report says why; the cycle is recorded
   `no-change` and the next one waits for new evidence (steps 5 to 7 are
   skipped);
4. compare the files that changed during the session with the report's
   `files` (see "What a cycle actually changed");
5. run the app's test again;
6. deploy (the app's `deploy` command, asked first unless `auto = true`);
7. wait for fresh evidence and measure every metric again until each metric
   the change named has `min_n` samples since it went live (or
   `verdict_within` runs out); judge every metric, named or not, and the
   cycle's outcome (see "Verdicts");
8. append everything to `.ccimprove/ledger.jsonl`;
9. stop, if the change is unresolved: it failed the test, was not deployed,
   made worse a metric with `stops = true`, or files changed with no report
   of a change (see
   "Unresolved changes"). Otherwise, the next cycle.

The app supplies only what ccimprove cannot know: how to wait for evidence, how
to measure, what may be changed, how to test, how to deploy, and its own rules
for a session. ccimprove already tells every cycle session how a cycle works
(evidence first, a hypothesis and what would disprove it, one change, the test,
the report) and its limits. **Don't repeat that in the app's cycle rules**, and
don't put waiting, restarting, deploying or reporting steps in them: ccimprove
does those.

## Environment

Every command in the adapter (wait, metric, test, deploy) runs through the
shell (`sh -c`) with the app root as its working directory and these in its
environment:

| variable | value |
|---|---|
| `CCIMPROVE_ROOT` | the app root (the directory holding `.ccimprove/`) |
| `CCIMPROVE_SINCE` | ISO-8601 UTC time, e.g. `2026-12-14T16:19:50+00:00`: the start of the window being measured |
| `CCIMPROVE_CYCLE` | the cycle number; empty under `ccimprove measure` |

## `[app]`

| field | type | default | what it is |
|---|---|---|---|
| `name` | string | required | the app's name, shown in every line ccimprove prints |
| `prompt` | string | `".ccimprove/cycle.md"` | the app's own rules for a cycle session, relative to the app root. Required to exist by `run` |
| `test` | string | `""` | shell command that must exit 0 before a change counts. ccimprove runs it after the session reports a change, whatever the report says about tests, because a report's claim is not proof. Its output goes to `.ccimprove/cycles/<n>/test.log`, not the terminal; a failure prints the last 20 lines and leaves the change in the tree, not deployed. Empty = no test |

What belongs in the cycle rules (`prompt`): what the app is and which of its
docs to read; where its evidence lives and how to read it (log formats, clocks
and time zones, probes, replay tools); the owner's rulings a change must never
undo; house rules for code in the tree. Write it for a capable engineer who has
never seen the app and has one cycle to find and fix one thing.

## `[change]`

| field | type | default | what it is |
|---|---|---|---|
| `may_change` | list of globs | required; may be `[]` only when `records` is not | files a cycle session may edit |
| `never_touch` | list of globs | `[]` | files never edited, even where `may_change` or `records` matches |
| `records` | list of globs | `[]` | files a cycle session may write as its own records (a review log, a verdict ledger), which are not a change to the app. Where a file matches both `records` and `may_change`, it is a record |

**Records.** Some apps want each cycle to leave a record of what it found
whether or not it changes anything: a review-only loop that appends its
verdicts to a log, say. A file matching `records`:

- may be written by the session, as `may_change` allows;
- is never counted as changed: it is not in the cycle's `files_changed` or
  `files_unreported`, so writing it in a cycle that reports `"changed": false`
  does not leave the cycle unresolved. The ledger lists it in
  `records_written`;
- never triggers the test or the deploy: those follow only a report of
  `"changed": true`, and a report's `files` may not list a record (it is
  refused). A cycle that wrote only records reports `"changed": false`.

A review-only app (one whose loop changes nothing) sets `may_change = []` and
`records` to where its reviews go. Records are still in the app's tree:
what reads them (a script the app's rules tell the session to run, the app
itself) is the app's business, as everything else in its tree is.

Globs are relative to the app root, or absolute (for a base project outside
it); `~` expands to the home directory. `**` matches across directories
(`engine/**` is everything under `engine/`), `*` and `?` match within one
directory (`src/*.py` does not match `src/a/b.py`). Symlinks are resolved on
both sides, so `/src/x/**` and the same tree through another path match alike.

How it is enforced: the cycle session gets a PreToolUse hook (`ccimprove hook
scope`) on Edit, Write, MultiEdit and NotebookEdit, and permission deny rules
for `.ccimprove/**` and every `never_touch` glob. An edit is refused when its
file is in `.ccimprove/`, matches `never_touch`, or matches no `may_change`
or `records` glob. The hook fails closed: if it cannot read the adapter it refuses every
edit. A shell command that writes files is not seen by the hook; the session
is told never to do that, and a file it changes that way inside `may_change`
(not `records`) is caught afterwards (see "What a cycle actually changed").

## `[evidence]`

| field | type | default | what it is |
|---|---|---|---|
| `wait` | string | `""` | shell command that blocks until there is something worth a cycle, then prints a short digest of it on stdout and exits. Required by `run` |
| `ready` | list of ints | `[0]` | exit codes meaning: evidence is here |
| `again` | list of ints | `[]` | exit codes meaning: nothing yet, call `wait` again at once |
| `verdict_within` | number of hours > 0 | absent | how long after a change goes live it may wait for its verdict. When it runs out the change is judged as it stands (see "Verdicts"). Absent = wait as long as it takes |

Any other exit code is an outage: it is printed, recorded in the ledger, and
`wait` is called again after 15 s, doubling to 15 minutes. A code may not be in
both lists.

`wait` is also how a change is verified: after a change goes live, `run` calls
`wait` again and measures after each return until it has enough samples. So
`wait` should return whenever there is new evidence, not only on a fault.
Every digest `wait` returns while a change is being verified is kept and
handed to the next cycle together (the last 4,000 characters), so evidence
that arrived during verification is not lost.

`verdict_within` is checked before each call of `wait` and each time it
returns (ready, again or an outage), not on a timer of its own: a `wait` that
blocks for up to 10 minutes before exiting with an `again` code gets it checked
at least every 10 minutes. A change already past its limit when `run` starts is
judged at once, without waiting.
A good shape: a watcher that blocks up to some number of seconds, exits 3 with
a digest at the first fault and 0 with "no fault" when the time is up, so
`ready = [3]`, `again = [0]`.

The digest is the only part of the evidence a session is handed; keep it short
and factual (what happened, when, the counts). ccimprove keeps its last 4,000
characters. The session reads anything else it needs itself.

## `[[metric]]`

One table per number a change is judged on; at least one.

| field | type | default | what it is |
|---|---|---|---|
| `name` | string | required, unique | the name a report uses to say which metrics its change should move |
| `command` | string | required | shell command that prints the measurement (below) |
| `better` | `"higher"` or `"lower"` | required | which way is improvement |
| `noise` | number | `0` | a change smaller than this is `flat` |
| `min_n` | integer ≥ 1 | `1` | samples needed since a change before it is judged on this metric |
| `timeout` | integer seconds | `600` | the command is stopped after this and the metric counts as failed |
| `stops` | bool | `true` | `true`: a `worse` verdict on this metric leaves the change unresolved and stops the loop. `false`: it is recorded and shown, and the loop goes on. For a metric judged on too few samples for one verdict to mean anything (one trade's profit), or an app that runs with nobody to resolve a stop |

**Output.** The command's last non-empty stdout line is either a JSON object
`{"value": <number>, "n": <whole number of samples>}` or a bare number (then
`n` is 1). Anything before the last line is ignored; stderr is ignored. A
non-zero exit, a timeout or an unreadable last line is an error, shown with
the command's output tail.

**Window.** Measure from `CCIMPROVE_SINCE` to now. Before a change, `SINCE` is
when the previous change went live (or 24 hours ago); after it, when this
change went live. The two windows are not the same length, so **report a rate
or a ratio** (deaths per hour, failures per 100 orders), never a total.

**n** is how many things the value was computed from (hours of play, trades,
orders). A change is judged on a metric only once `n` reaches `min_n` since it
went live, so set `min_n` to the smallest sample you would trust.

### Verdicts

After a change goes live, **every** metric in the adapter is measured and
judged, not only those the report names. The session names the metrics its
change should move; it does not choose what judges the change. A change that
cuts deaths by avoiding every fight is caught by the goals metric it did not
name.

The report's named metrics are what verification waits on: `run` keeps
waiting for evidence until each of them has `min_n` samples since the change
went live, or until `[evidence].verdict_within` runs out. The others are
judged as they stand at that moment. When `verdict_within` runs out, every
metric is judged as it stands: a named one short of its `min_n` is `too-few`,
and the verdict entry records `expired`.

Each metric gets one verdict, comparing the reading after the change with the
one taken before the cycle:

| verdict | when |
|---|---|
| `better`, `worse` | it moved by at least `noise`, in or against its `better` direction |
| `flat` | it moved by less than `noise` |
| `too-few` | `n` < `min_n`: not enough evidence yet, so no judgment. Normal for an unnamed metric that samples slowly; for a named one, only when `verdict_within` ran out |
| `no-baseline` | the reading before the cycle failed |
| `failed` | the reading after the change failed |

The cycle gets one **outcome** from those:

| outcome | when |
|---|---|
| `regressed` | any metric, named or not, is `worse` |
| `improved` | none is worse and a named one is `better` |
| `inconclusive` | none is worse or better and a named one is `too-few`, `no-baseline` or `failed` |
| `flat` | otherwise |

`regressed` leaves the change unresolved and stops the loop (see "Unresolved
changes") when a metric that got worse has `stops = true`, the default. The
verdict entry lists every metric that got worse in `regressions`, and those
that stop the loop in `stopping`. A regression only on metrics with
`stops = false` is recorded and printed, and the loop goes on. Either way the
next session is shown the verdict. A difference beyond `noise` with `n` ≥ `min_n` is a measured
difference, not a statistically established one; set `noise` and `min_n` to
what you would trust for that metric (design, Open 1).

## `[deploy]`

| field | type | default | what it is |
|---|---|---|---|
| `command` | string | `""` | shell command that puts a change live (restart a process, rebuild an image). Empty = a change is live as soon as it is made |
| `auto` | bool | `false` | `true`: run it as soon as the test passes. `false`: print it and ask `Deploy now? [y/N]` |

A declined deploy leaves the change in the tree and records it as
`deploy-declined`; it is not judged. Under `run --headless` there is no one to
ask, so with `auto = false` the change is recorded `deploy-waiting`. A deploy
command that exits non-zero is `deploy-failed`. All three leave the change
unresolved and stop the loop.

## `[session]`

How cycle sessions run. Each is passed to ccloop; `ccimprove run --model`,
`--effort` and `--cutoff` override it for that run.

| field | type | default | what it is |
|---|---|---|---|
| `model` | string | `""` | model for cycle sessions. Empty = ccloop's default |
| `effort` | string | `""` | effort for cycle sessions. Empty = ccloop's default |
| `cutoff` | integer ≥ 0 | absent | ccloop's relay cutoff, in thousands of tokens: when a session's context reaches it, ccloop relays to a fresh session that carries on the same cycle. `0` = relay only when the context window fills. Absent = ccloop's default (250) |

## The report a cycle session sends

A cycle ends when its session pipes one JSON object to `ccimprove report` and
it is accepted (this is in every session's instructions; an app does not need
to repeat it):

```
ccimprove report <<'EOF'
{"changed": true, "cause": "...", "change": "...", "files": ["engine/x.py"],
 "tests": "...", "metrics": ["deaths_per_hour"], "next": "..."}
EOF
```

| field | type | required | what it says |
|---|---|---|---|
| `changed` | bool | always | whether this cycle changed files; records (`[change].records`) are not a change |
| `cause` | string | always | what the evidence showed and the cause found, or why none was found |
| `change` | string | when changed | what was changed and why it addresses the cause |
| `files` | list of strings | when changed | every file the change touched, relative to the app root or absolute; checked against what actually changed. A record is refused here |
| `tests` | string | when changed | the tests run and their result |
| `metrics` | list of metric names | when changed | the adapter's metrics this change should move: what verification waits on. Every metric is judged regardless |
| `upstream` | string | no | a cause found outside `may_change`, with its evidence, for whoever owns that code |
| `next` | string | no | the open hypothesis for the next cycle |

`"changed": false` is a valid report, not a failure: the session found no
cause the evidence proves, or none worth changing, or one outside
`may_change` (then in `upstream`). Its `cause` says which. Nothing is tested
or deployed; the cycle is recorded `no-change`.

A refused report prints every problem and writes nothing; the session fixes it
and sends it again. An accepted one is stored as
`.ccimprove/cycles/<n>/report.json` and ends the session.

## What a cycle actually changed

The report's `files` is the session's claim; ccimprove checks it. Just before
the session starts, it records the size and modification time of every file
the session may write (`may_change` and `records`, less `never_touch`,
skipping `.git`, `.ccimprove`, `.ccloop`, caches such as `__pycache__` and
`node_modules`, and macOS AppleDouble files, `._name`, which the OS writes
beside a file on a share that cannot hold its extended attributes). When the
session ends it records them again. The files that differ are what changed
during the session, so edits the owner made before the cycle are not counted.
ccimprove reads the tree for this and writes nothing; it does not use git, and
an app need not.

The cycle's ledger entry holds `files_changed` (what changed, records
excluded), `files_unreported` (what changed but the report does not list) and
`records_written` (the records the session wrote), and `run` prints the
records written and the unreported files. Files that changed in a cycle whose
session sent no report, or reported no change, leave the cycle unresolved;
records do not.

Its limits: anything else that writes inside `may_change` while the session
runs (the app itself, the session's own test runs writing output there) shows
as changed too, so unreported files are recorded and shown, not refused; and a
file outside `may_change` is not watched at all. Keep generated output out of
`may_change`. Isolation (a sandbox or a separate worktree) is not provided:
the scope hook and this check are guards for an owner at the terminal, not a
security boundary.

## Unresolved changes

`run` never starts a cycle on top of a change it could not judge cleanly. A
cycle leaves its change **unresolved** when:

- the app's test failed (`tests-failed`), or the deploy was declined, waiting
  or failed (`deploy-declined`, `deploy-waiting`, `deploy-failed`): the
  change is in the tree and not live;
- its outcome is `regressed` on a metric with `stops = true`: the change is
  live and made that metric worse;
- files changed during a session that sent no report (`no-report`,
  `stopped`) or reported `"changed": false`. Records (`[change].records`) do
  not count.

`run` prints why and stops (exit 1). ccimprove does not revert anything: how a
change is backed out is the app's business (git, a redeploy, a manual edit),
and the tree may hold the owner's own work. Revert it, fix it or keep it on
purpose; the next `ccimprove run` shows the unresolved cycle and asks:

```
Has cycle 7's change been reverted, fixed or kept on purpose? [y/N]
```

`y` records a `resolved` entry in the ledger and the loop goes on; the next
session is told the owner resolved it and to check the tree before building on
it. Anything else stops again. Under `--headless` there is no one to ask, so
`run` refuses until it has been answered in a terminal.

## Files ccimprove keeps in `.ccimprove/`

| file | what |
|---|---|
| `adapter.toml`, `cycle.md` | the app's; commit them |
| `ledger.jsonl` | every measurement, outage, cycle, verdict and resolution, one JSON object per line, append-only; the only state `run` keeps, and the history each cycle session searches before choosing a hypothesis |
| `cycles/<n>/report.json` | each cycle's report |
| `cycles/<n>/test.log` | the output of the app's test, run after that cycle's report |
| `run.lock` | held while `run` runs (one `run` per app tree); a lock left by a dead process is taken over |

Whether to commit `ledger.jsonl` and `cycles/` is the app's choice. Never
commit `run.lock`.
