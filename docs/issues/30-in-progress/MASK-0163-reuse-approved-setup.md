---
schema: "implement-rfc.card.v1"
id: "MASK-0163"
title: "Reuse approved setup in linked worktrees"
status: "In Progress"
rfcs: ["RFC-MASK-0030"]
closeout_for: ["RFC-MASK-0030"]
depends_on: []
priority: "P1"
---

# Reuse approved setup in linked worktrees

RFC_BASE_SHA: `972aae2599178e16c9992dbef594c5d0f98d82d9`. Planned cards: this one.

Deliver [RFC-MASK-0030](../../rfcs/RFC-MASK-0030-reuse-approved-setup.md): record
approved setup, let a project opt in with `integration approve --reuse-setup`, and
run already approved setup from the `worktree-setup` event.

Use disposable repositories and MASK homes. The live MASK installation runs from this repository's main checkout, so
develop on a branch in a separate worktree and land it after the checks pass.
Turning the feature on for real projects is a separate, owner-approved step.

| Criterion | Check | Outcome | Commit |
|---|---|---|---|
| RFC-MASK-0030-AC01 | Reproduced stale-source failure, then the same command with the grant | Pending | |
| RFC-MASK-0030-AC02 | Refusals run no setup and create no record | Pending | |
| RFC-MASK-0030-AC03 | Role reuse precedence, interruption, and changes before launch | Pending | |
| RFC-MASK-0030-AC04 | Preview, inspection, output, cleanup and documentation | Pending | |
