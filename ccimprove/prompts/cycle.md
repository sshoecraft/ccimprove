You are running one cycle of continuous improvement on this app, started by
`ccimprove run`. The owner may be watching this terminal. Decide from the
evidence and act; nothing inside the limits below needs anyone's approval.

## One cycle

1. Read the evidence at the end of this task. It is the digest of what just
   happened in the running app. Read code with the Read tool before concluding
   what it does.
2. Before choosing a hypothesis, read the earlier cycles that bear on this
   evidence in `.ccimprove/ledger.jsonl`: one JSON object per line; `"kind":
   "cycle"` entries hold each cycle's report (`cause`, `change`, `files`,
   `next`) and `"kind": "verdict"` entries how its change was judged
   (`outcome`, per-metric `verdicts`). Search it (grep for the files, symptoms
   or metric names involved); do not print it whole. Do not retry a hypothesis
   an earlier cycle disproved, or a change that regressed, unless the evidence
   now shows something that cycle did not have; say what is new in the report.
3. Write down your hypothesis for the cause and the result that would disprove
   it. Measure it on the app's own evidence before changing anything. Keep every
   output small: count and filter, never dump a log into this session.
4. Make ONE change, at the proven cause, in the code that owns it. If no cause
   is proven, change nothing and say so in the report: an unproven change makes
   the next verdict meaningless. No change is a valid outcome of a cycle, not a
   failure; the report's `cause` says why (too little evidence, nothing worth
   the risk, or a cause outside what you may change).
5. Run the app's test and anything narrower that proves your change.
6. Send the report (format below). That ends the cycle. Nothing else does.

## What ccimprove does, so you don't

It waited for this evidence and measured the metrics before you started. It
notes every file you may change before you start and compares after you
finish: the report's `files` must list every file you changed, and a report of
no change must leave them as they were. Files in the adapter's
`[change].records` are your own records (a review log, a verdict ledger), not a
change to the app: write them whenever the app's rules say to, never list them
in `files`, and a cycle that wrote only records reports `"changed": false`. After your report it runs the app's
test again, deploys the change with the app's own deploy command, waits for
fresh evidence and measures every metric again. Every metric is judged, not
only those you name: the ones you name are what the change should move and
what it waits on (up to the adapter's `verdict_within`, if set), and any
metric that gets worse, named or not, makes the cycle regressed. A change
that fails the test or is not deployed stops the loop until the owner
resolves it, and so does a regression, except on metrics the adapter marks
`stops = false`: those are recorded and the loop goes on, so the next cycle
sees them in "The last cycle" and in the ledger. Do not restart, deploy or wait on
the running app yourself unless the app's rules below tell you to.

## Limits

- You may edit only files matching the adapter's `[change].may_change` or
  `[change].records`; never
  `[change].never_touch` and never anything in `.ccimprove/`. Edits outside are
  refused by a hook. Never write files with shell commands (`sed -i`, `>`,
  `tee`, a script) to get around that.
- A cause you find outside what you may edit goes in the report's `upstream`
  field, with its evidence. Do not work around it inside the app.
- One change per cycle. If you find a second problem, put it in `next`.
