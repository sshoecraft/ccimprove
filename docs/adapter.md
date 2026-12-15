# The adapter

An app adopts ccimprove by writing one file in its own tree,
`.ccimprove/adapter.toml`, plus the cycle rules it points to
(`.ccimprove/cycle.md` by default). `ccimprove init` writes both as templates.
The app writes them; ccimprove only reads them. Everything ccimprove does to
an app goes through this file.

One adapter per app. An app that builds on a shared base project (two apps on
one common library, say) has its own adapter; the base has none. Whether a cycle may change the base is the app's choice, made by
listing the base's paths in `[change].may_change`.

## What ccimprove does, and what the app supplies

`ccimprove run` repeats one cycle:

1. measure the app's metrics;
2. wait for evidence (the app's `wait` command);
3. start one Claude Code session (ccloop, interactive in the terminal) that
   reads the evidence, proves a cause, makes one change, runs the app's test
   and sends a report;
4. run the app's test again;
5. deploy (the app's `deploy` command, asked first unless `auto = true`);
6. wait for fresh evidence and measure again until each metric the change
   named has `min_n` samples since it went live; record better, worse or flat;
7. append everything to `.ccimprove/ledger.jsonl`.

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
| `may_change` | list of globs | required, non-empty | files a cycle session may edit |
| `never_touch` | list of globs | `[]` | files never edited, even where `may_change` matches |

Globs are relative to the app root, or absolute (for a base project outside
it); `~` expands to the home directory. `**` matches across directories
(`engine/**` is everything under `engine/`), `*` and `?` match within one
directory (`src/*.py` does not match `src/a/b.py`). Symlinks are resolved on
both sides, so `/src/x/**` and the same tree through another path match alike.

How it is enforced: the cycle session gets a PreToolUse hook (`ccimprove hook
scope`) on Edit, Write, MultiEdit and NotebookEdit, and permission deny rules
for `.ccimprove/**` and every `never_touch` glob. An edit is refused when its
file is in `.ccimprove/`, matches `never_touch`, or matches no `may_change`
glob. The hook fails closed: if it cannot read the adapter it refuses every
edit. A shell command that writes files is not seen by the hook; the session
is told never to do that.

## `[evidence]`

| field | type | default | what it is |
|---|---|---|---|
| `wait` | string | `""` | shell command that blocks until there is something worth a cycle, then prints a short digest of it on stdout and exits. Required by `run` |
| `ready` | list of ints | `[0]` | exit codes meaning: evidence is here |
| `again` | list of ints | `[]` | exit codes meaning: nothing yet, call `wait` again at once |

Any other exit code is an outage: it is printed, recorded in the ledger, and
`wait` is called again after 15 s, doubling to 15 minutes. A code may not be in
both lists.

`wait` is also how a change is verified: after a change goes live, `run` calls
`wait` again and measures after each return until it has enough samples. So
`wait` should return whenever there is new evidence, not only on a fault.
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

**Verdicts**, per metric named in the report, comparing the reading after the
change with the one taken before the cycle: `better`, `worse`, `flat` (moved
less than `noise`), `too-few` (n < min_n; only seen if verification is
interrupted), `no-baseline` (the before reading failed), `failed` (the after
reading failed).

## `[deploy]`

| field | type | default | what it is |
|---|---|---|---|
| `command` | string | `""` | shell command that puts a change live (restart a process, rebuild an image). Empty = a change is live as soon as it is made |
| `auto` | bool | `false` | `true`: run it as soon as the test passes. `false`: print it and ask `Deploy now? [y/N]` |

A declined deploy leaves the change in the tree and records it as
`deploy-declined`; it is not judged. Under `run --headless` there is no one to
ask, so with `auto = false` the change is recorded `deploy-waiting`.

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
| `changed` | bool | always | whether this cycle changed files |
| `cause` | string | always | what the evidence showed and the cause found, or why none was found |
| `change` | string | when changed | what was changed and why it addresses the cause |
| `files` | list of strings | when changed | every file the change touched |
| `tests` | string | when changed | the tests run and their result |
| `metrics` | list of metric names | when changed | the adapter's metrics this change should move; only these are judged |
| `upstream` | string | no | a cause found outside `may_change`, with its evidence, for whoever owns that code |
| `next` | string | no | the open hypothesis for the next cycle |

A refused report prints every problem and writes nothing; the session fixes it
and sends it again. An accepted one is stored as
`.ccimprove/cycles/<n>/report.json` and ends the session.

## Files ccimprove keeps in `.ccimprove/`

| file | what |
|---|---|
| `adapter.toml`, `cycle.md` | the app's; commit them |
| `ledger.jsonl` | every measurement, outage, cycle and verdict, one JSON object per line, append-only; the only state `run` keeps |
| `cycles/<n>/report.json` | each cycle's report |
| `cycles/<n>/test.log` | the output of the app's test, run after that cycle's report |
| `run.lock` | held while `run` runs (one `run` per app tree); a lock left by a dead process is taken over |

Whether to commit `ledger.jsonl` and `cycles/` is the app's choice. Never
commit `run.lock`.
