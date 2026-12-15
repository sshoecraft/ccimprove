---
name: feedback-ccimprove-is-an-interactive-cli-keep-scope-to-what-was-asked
description: ccimprove is an interactive CLI (ccimprove run in a terminal); owner rejected scheduled reviews, launchd, canaries, per-instance versions as over-des…
metadata:
  type: feedback
tags: [owner, scope, ccimprove, planning]
---

Owner, while ccimprove was being designed: "This is going to be an interactive CLI app. 99.9% of the time it's going to be: ccimprove run." and "can we just get a ccimprove run working first before you go fucking batshit crazy?"

Rejected as over-design in that session: per-instance version pinning and canary rollout ("Do you honestly think I wanna manage separate instances by versions for the rest of my life?"), launchd/scheduled review machinery, review --day/--week/--month flags, an adapter for a shared base project. Also: when he says "just say okay", say okay and stop; don't exit plan mode until he expressly says to.

**Why:** each extra mechanism became something the owner would have to operate forever, and the core loop did not exist yet.

**How to apply:** build what was asked first. Propose an addition only when the working loop shows a need, as one sentence, not as a design. A `ccimprove review` (one cycle since the last review, refusing while `run` holds the lock) was agreed in principle and deferred.

Also corrected: headless ccloop draws on the subscription (ccloop's README; `--accept-api-cost` has no effect). Another project's note claiming headless bills a metered API described an older ccloop: check the tool's own current docs before citing another project's note about it.
