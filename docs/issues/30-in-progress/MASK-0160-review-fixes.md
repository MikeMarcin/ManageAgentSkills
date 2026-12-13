---
schema: "implement-rfc.card.v1"
id: "MASK-0160"
title: "Preserve held versions and make local planning, reporting and execution agree"
status: "In Progress"
rfcs: []
depends_on: []
priority: "P1"
metadata: {"milestone_plan":{"id":"review-fixes","path":"docs/rfcs/plans/review-fixes/milestone-plan.json"}}
---

# Correct the local CLI findings from the December 12 review

Baseline `e3c0c57ba4344e8d34625494e0409dc72ba98bbd`. Work directly in one
local CLI milestone alongside the cache case in MASK-0147. Keep public CLI
contracts and recovery compatibility. Preserve the untracked RFC draft.

## Acceptance

- AC1. Share version-retention rules and prevent missing locks from moving held
  versions during repair, registration and unrelated selection changes.
- AC2. Validate control transitions before review. Preserve existing exact rows
  when restoring newly declared bindings and protect missing declarations.
- AC3. Keep executable updates explicit. Preserve catalog refresh, offline and
  approved-plan behavior. Report machine effects across consumer failures.
- AC4. Isolate scope health and per-target observations in status and list.
- AC5. Reduce repeated Git processes in multi-checkout apply while preserving
  preflight, live ownership, interruption and final checks. Test independent
  commits through observed Git actions without assuming unique object IDs.
- AC6. Keep fleet receipt operations behind a local journal interface, document
  changes and run focused public CLI and recovery checks in temporary fixtures.
