# ccimprove

Continuous improvement for an app, run by Claude Code. The app says how to
wait for evidence, how to measure itself, what may be changed and how a change
goes live; `ccimprove run` does the rest, one cycle at a time: measure, wait
for evidence, one Claude Code session that proves a cause and makes one change,
test, deploy, judge the change on fresh evidence, record, repeat. A session
that proves no cause changes nothing and says why; that is a valid outcome,
recorded like any other, and the loop waits for new evidence.

The session proposes; it does not judge itself. ccimprove runs the app's test
itself rather than trusting the report, judges a change on every metric the
app defines (not only those the session names, so a change that improves one
number by breaking another is caught), and checks the files that actually
changed against the files the report lists. A change that fails its test, is
not deployed or makes any metric worse stops the loop until the owner backs it
out, fixes it or keeps it; ccimprove never reverts the app's tree itself. The
app, not the session, can mark a metric too noisy to stop the loop on
(`stops = false`: its regressions are recorded, the loop goes on) and cap how
long a change waits for its verdict (`verdict_within`), and name where a
session writes its own records (`records`: a review log, say), which are never
counted as a change.
Each session searches the earlier cycles before choosing a hypothesis.

```
cd ~/src/myapp
ccimprove init       # .ccimprove/adapter.toml and cycle.md, to fill in
ccimprove measure    # prove the app's metrics work
ccimprove run        # the loop, interactive in this terminal
```

The system being improved is the app, not Claude Code. An app's own agent
learning from its own outcomes is a different loop and stays with the agent
(see `docs/design.md`).

## Docs

- `docs/getting-started.md`: install, init, measure, run.
- `docs/adapter.md`: the adapter, field by field; the metric output; the report
  a cycle session sends. This is the contract an app implements.
- `docs/design.md`: what the loop is, why it is shaped this way, what is open.

## Requires

Python 3.9+, Claude Code, and ccloop from
[ccenv](https://github.com/sshoecraft/ccenv) on PATH. ccimprove changes
nothing in ccenv.

## Tools

- `tools/transcripts.py {sessions,dump,humans,tools,synthetic} PATH...`: reads
  Claude Code session transcripts as evidence (outages, usage-limit and login
  errors, what people typed, tool use). Useful in a metric or a wait command
  when the app is itself a Claude Code agent.

## License

MIT. See [LICENSE](LICENSE).
