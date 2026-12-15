---
schema: "implement-rfc.card.v1"
id: "MASK-0160"
title: "Preserve held versions and make local planning, reporting and execution agree"
status: "Done"
rfcs: []
depends_on: []
priority: "P1"
metadata: {"milestone_plan":{"id":"review-fixes","path":"docs/rfcs/plans/review-fixes/milestone-plan.json"}}
acceptance: [{"criterion":"AC1","outcome":"pass","revision":"5d1207d73995d7819d38134137e272c72213cd25","evidence":{"kind":"observation","detail":"tests.test_local_transitions removed a held lock after publishing a changed skill. Repair, register and install of another skill all refused lock.missing in preview and live runs. The declaration and deployed link stayed unchanged. A new registration also refused the held moving selector without evidence."}},{"criterion":"AC2","outcome":"pass","revision":"5d1207d73995d7819d38134137e272c72213cd25","evidence":{"kind":"observation","detail":"The public register and repair previews applied by hash after a declaration-only addition, preserving the previous exact row. Adding the first binding and tap worked. Changed prior agent selections and missing declarations refused before approval. An altered retained commit in an additive recovery record refused recovery.conflict."}},{"criterion":"AC3","outcome":"pass","revision":"5d1207d73995d7819d38134137e272c72213cd25","evidence":{"kind":"observation","detail":"tests.test_refresh_v2 and tests.test_launcher exercised local program clones. A failed install reported the catalog fetch and left HEAD alone. Only explicit update advanced a compatible candidate or requested migration review. Offline, no-update and approved-plan paths retained their fetch boundaries."}},{"criterion":"AC4","outcome":"pass","revision":"5d1207d73995d7819d38134137e272c72213cd25","evidence":{"kind":"observation","detail":"tests.test_local_transitions kept the personal scope ready with drift in the project. One collision yielded five linked of six expected. Tracked and ignored link diagnostics agreed even for a tracked link in an ignored directory."}},{"criterion":"AC5","outcome":"pass","revision":"5d1207d73995d7819d38134137e272c72213cd25","evidence":{"kind":"observation","detail":"Git Trace2 during offline independent upgrades across 1, 2, 4 and 8 checkouts measured [96, 176, 336, 656] Git starts and [15, 30, 60, 120] HEAD checks, versus [96, 216, 576, 1776] starts at e3c0c57. A concurrent edit in a different root interrupted publication before registry commit and recovered after restoration. tests.test_upgrade_groups verified separate commit commands with fixed dates."}},{"criterion":"AC6","outcome":"pass","revision":"5d1207d73995d7819d38134137e272c72213cd25","evidence":{"kind":"observation","detail":"The fleet journal module is in the runtime inventory. tests.test_fleet_rpc and the combined fleet setup fixture covered interruption, rollback and contribution publication. Pinned recovery, public CLI, launcher and documentation checks passed. The 76-test review run included the 74 original cases and two migration tests. The 22 focused edge tests and 37 recovery tests ran on the final code with disposable homes and local bare remotes. No native qualification or live deployment was attempted."}}]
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
