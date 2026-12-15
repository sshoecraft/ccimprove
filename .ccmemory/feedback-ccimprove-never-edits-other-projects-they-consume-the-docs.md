---
name: feedback-ccimprove-never-edits-other-projects-they-consume-the-docs
description: Sessions in ccimprove change no other project's files; each app writes its own adapter from ccimprove's docs
metadata:
  type: feedback
tags: [owner, docs, adapters, scope]
---

Owner: "this session does NOT make any changes to any other project's files. ALL other projects using ccimprove will consume the docs and implement per the docs."

**Why:** each app has its own Claude Code session and rules; ccimprove's docs are the contract they implement against. A gap found while an app adopts ccimprove is a defect in ccimprove's docs or code, fixed here.

**How to apply:**
- Never write an adapter, `cycle.md`, metric tool or anything else into an app's tree, not even to verify ccimprove. Verify with a scratch app in the session scratchpad.
- Every adapter field, the report JSON, the metric output contract and the hook's behaviour must be in `docs/` precisely enough for another session to implement without asking.
- A shared base project that apps build on is not an app: it gets no adapter.
- The repository is public: nothing specific to any app goes in a tracked file (that is `CLAUDE.local.md` and `local/`).
