---
schema: "implement-rfc.card.v1"
id: "MASK-0163"
title: "Reuse approved setup in linked worktrees"
status: "Done"
rfcs: ["RFC-MASK-0030"]
closeout_for: ["RFC-MASK-0030"]
depends_on: []
priority: "P1"
acceptance: [{"criterion":"RFC-MASK-0030-AC01","outcome":"pass","revision":"ac1562a6de0fb9e210fb5f44c70b7c7b1588db46","evidence":{"kind":"observation","detail":"tests.test_setup_reuse: with the source checkout behind, a worktree locking newer bytes and changed inputs, and approval only in the personal scope, the worktree-setup command exits 4 with reason not_granted and zero launches. With the grant, the same command in that worktree and in a fresh one exits 0 after one launch each, passes status --check, and matches roles from an independently reviewed repair. A repeat changes nothing."}},{"criterion":"RFC-MASK-0030-AC02","outcome":"pass","revision":"ac1562a6de0fb9e210fb5f44c70b7c7b1588db46","evidence":{"kind":"observation","detail":"tests.test_setup_reuse: unapproved version, added action, revoked or dropped grant, clone, another repository's worktree, development link, missing input, and edited or unmanaged roles each exit 4 with no launch. Dry run, check and the five other events launch nothing. Failed, declined, partly preserved and reused setup leave records unchanged. Completing the offered register review lets the next worktree succeed."}},{"criterion":"RFC-MASK-0030-AC03","outcome":"pass","revision":"ac1562a6de0fb9e210fb5f44c70b7c7b1588db46","evidence":{"kind":"observation","detail":"tests.test_setup_reuse: a matching role set restores with zero launches. Process exit after launch intent, after the script and during publication is resolved by repair without a rerun. Late changes to an input, role destination, record, grant or stored package return plan.stale with zero launches and no journal."}},{"criterion":"RFC-MASK-0030-AC04","outcome":"pass","revision":"ac1562a6de0fb9e210fb5f44c70b7c7b1588db46","evidence":{"kind":"observation","detail":"tests.test_setup_reuse covers preview terms, required and stale hashes, inspection, human output, capabilities, damaged or unwritable records, and two-step cleanup. Guides and architecture docs describe the rule, tradeoff and T3 Code use. verify_documentation reported 0 violations."}}]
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
| RFC-MASK-0030-AC01 | Reproduced stale-source failure, then the same command with the grant | Pass | `ac1562a` |
| RFC-MASK-0030-AC02 | Refusals run no setup and create no record | Pass | `ac1562a` |
| RFC-MASK-0030-AC03 | Role reuse precedence, interruption, and changes before launch | Pass | `ac1562a` |
| RFC-MASK-0030-AC04 | Preview, inspection, output, cleanup and documentation | Pass | `ac1562a` |

Verified on macOS with Python 3.14 in disposable repositories and MASK homes. The
15 tests in `tests.test_setup_reuse` cover the criteria through the public CLI, and
`tests.test_fleet_setup` covers fleet-applied approval. The full suite ran 744 tests
with 10 skipped and 6 failed. The same 6 tests fail at the RFC base commit. An
attended T3 Code worktree, native Windows and independent review were not exercised.
Direct self-review.
