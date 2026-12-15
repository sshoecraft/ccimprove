# ccimprove design

## What it is

A continuous improvement loop run by Claude Code: a Claude Code session
improves a running system from the evidence that system produces. Wait for
evidence, find the cause, make one change, verify it on the same kind of
evidence, record it, repeat. It never finishes; it is judged by whether the
system's measured results move.

The system being improved is the app, not Claude Code. When the app is itself
an agent (a game-playing bot, an autonomous trader), that is why this is
"improve" and not "self-improvement": the agent improving itself is a
different loop, and it is not this project's (see "Two loops").

## Two loops

| | The improvement loop (this project) | The agent's own learning |
|---|---|---|
| Who changes what | a Claude Code developer session changes the system | the running agent changes what it knows |
| Evidence | logs, recordings, databases, reports, the agent's outcomes | its own observations and outcomes |

The improvement loop reads the agent's loop as evidence: what it recorded,
what it labelled, how its outcomes went. It never writes into the agent's
memory, notes or prompt; those are the agent's and its owner's.

## What it builds on, unchanged

- **ccloop** (ccenv): relays a session to a fresh one when its context fills,
  re-feeds it when it stops before its criteria are met, and ends it when they
  are. Every cycle session is a ccloop run.
- **ccdirector** (ccenv): not used, but the pattern for starting a ccloop
  session with deny rules and a run marker comes from its `session.py`.

ccimprove changes neither, and needs nothing from ccenv but `ccloop` on PATH.

## Why a project of its own

- **Not ccenv.** ccenv's installer runs into every Claude Code session on a
  machine, including any agent's own sessions. An improvement engine there
  would reach every agent without anyone deciding it should, and the line
  between the improver and the agent would be prose only.
- **Not each app alone.** The first app to grow such a loop paid for lessons
  (below) that every other app would otherwise pay for again; the open
  problems are the same everywhere.

## The cycle

Wait for evidence → hypothesis and what would disprove it → instrument before
changing → one change at the proven cause → verify on fresh evidence of the
same kind → record → next.

Lessons the first such loop paid for, which ccimprove carries for every app:

- **A program runs the loop; one session per cycle.** A main session that
  streamed every event of a running system into its own context died on
  "Prompt is too long" in the middle of a diagnosis, and the system then ran
  unattended for hours.
- **Block on the evidence, don't stream it.** One blocking command that
  returns a single digest at the first thing worth a cycle, never a live tail
  or a monitor pipeline.
- **Keep every output small.** Count and filter; hand bulk extraction to a
  subagent.
- **Know each evidence source's clock.** Logs, recordings and databases of one
  app can each be in a different time zone.
- **Done is checked, not claimed.** A session's report that its tests passed
  is not proof; ccimprove runs the app's test itself before a change counts.

## What each app supplies

An adapter in the app's own tree, `.ccimprove/adapter.toml`, written by the
app's own session from `docs/adapter.md`; ccimprove never writes into an app.
One adapter per app. An app built on a shared base project has its own
adapter and the base has none; whether a cycle may change the base is the
app's choice, made in its adapter. The adapter says:

- **Evidence:** a command that blocks until there is something worth a cycle
  and prints a digest.
- **Metrics:** the app's own commands, each printing a value and a sample
  count over a window; ccimprove knows only their names, direction, noise and
  minimum sample.
- **Change scope:** what a cycle may change and what it must never touch,
  enforced by a hook and deny rules, not only stated.
- **Test and deploy:** the app's own commands; ccimprove runs them, the cycle
  session never does.
- **The app's rules for a cycle,** in a file of its own.

## The runner

`ccimprove run`, interactive, in the foreground of a terminal: measure, wait
for evidence, one interactive ccloop cycle session, the app's test, deploy,
verify on fresh evidence, record in `.ccimprove/ledger.jsonl`, repeat. A
program, not a model, runs the loop, so the loop's continuity never depends on
a session's context. Not a ccdirector mode: that is built for a finite goal
behind a gate, with many workers on a plan; this loop is one change at a time
and never finishes.

## What the loop has to close

Each of these was found in real apps before ccimprove existed, and each is a
reason for part of this design.

1. **Nothing measures the system in a form the loop uses.** Criteria boards
   left unmeasured for months; daily reports that go only to a person. Hence
   metrics as the app's own commands, run by the loop before and after every
   change.
2. **Lessons are not tied to whether they were followed or what followed.**
   An agent wrote rules into its own notes and broke them the same day; an
   agent read only the one-line index of its memory, never the bodies. Hence
   verdicts recorded per change, per metric.
3. **Judging whether a change helped, against noise.** Some apps produce a
   handful of samples a day, too few to separate a change from drift; others
   produce evidence in minutes but change faster than any one fix can be
   judged. Hence `noise` and `min_n` per metric, and one change per cycle.
4. **Infrastructure noise mixed into the result.** An agent idle for days
   behind usage limits or an expired login, with nothing to notice; a broker
   expiring orders at each session close. A result has to be read with its
   outages beside it, not pooled with them. Hence outages recorded in the
   ledger next to the measurements.
5. **The loop's own continuity.** Hence a program, not a session, as the
   runner, and all state in the ledger.

## Decided

- A project of its own, depending on ccenv's ccloop without changing it.
- Its scope is the improvement loop. An agent's own learning stays with the
  agent.
- Claude Code only.
- The runner is `ccimprove run`, an interactive CLI.
- One adapter per app, in the app's tree, written by the app's own session
  from ccimprove's docs.
- Public, with nothing specific to any app in the repository.

## Open

1. **"Did it help" on small samples.** `min_n` per metric keeps a change from
   being judged on too few samples, but two changes aimed at the same slow
   metric can still overlap before either is judged.
2. **A review** (`ccimprove review`): one cycle since the last review, refused
   while `run` holds the lock, for apps whose evidence comes once a day.
   Agreed in principle, not built.
3. **What an agent is shown about its own results,** if anything. Showing an
   agent its numbers can steer it; whether that is wanted is each app owner's
   call.
