---
name: feedback-behavior-in-prompts-must-also-be-in-the-public-docs
description: Any loop behavior stated in prompts/cycle.md (or code) must also be in README/design/adapter docs; readers of the docs alone are the audience
metadata:
  type: feedback
---

An outside reviewer reading only README, docs/design.md, docs/adapter.md and CHANGELOG could not tell that a cycle may legitimately change nothing: only `ccimprove/prompts/cycle.md` said so. Owner: "if chatgpt was not able to verify that doing nothing is okay, then you didn't update the readme files or the docs correctly."

**Why:** apps adopt ccimprove from the docs alone (their own sessions write adapters from docs/adapter.md), and reviewers read only the docs. Behavior that lives only in a session prompt or in code is invisible to both.

**How to apply:** when a change adds or relies on loop behavior (an outcome, a status, what a session may or may not do), check that README, docs/design.md and docs/adapter.md state it, not only cycle.md or loop.py. Related: [[feedback-ccimprove-never-edits-other-projects-they-consume-the-docs]].
