---
schema: "implement-rfc.card.v1"
id: "MASK-0154"
title: "Implement durable macOS identity for registered scopes"
status: "Done"
rfcs: ["RFC-MASK-0027"]
depends_on: ["MASK-0152"]
closeout_for: ["RFC-MASK-0027"]
metadata: {"milestone_plan":{"id":"durable-macos-directory-identity","path":"docs/rfcs/plans/durable-macos-directory-identity/milestone-plan.json"}}
acceptance: [{"criterion":"AC01","outcome":"pass","revision":"eb59169b86a09fe9ba19c6f9be6d36a3cb8d8192","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"Both scopes kept native APFS continuity with approvals and overrides intact. The rebind restored an independently observed matching repository boundary for two checkouts and preserved unrelated approvals."}},{"criterion":"AC02","outcome":"pass","revision":"eb59169b86a09fe9ba19c6f9be6d36a3cb8d8192","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"Both native signed upgrade runs applied both scopes with applied_verified and preserved the device descriptor, authority epoch and controller enrollment."}},{"criterion":"AC03","outcome":"pass","revision":"eb59169b86a09fe9ba19c6f9be6d36a3cb8d8192","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"Native path, inode and volume replacements were refused. Recovery preserved the journal and controls when presented with a conflicting UUID at the reviewed root or parent boundary."}},{"criterion":"AC04","outcome":"pass","revision":"eb59169b86a09fe9ba19c6f9be6d36a3cb8d8192","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"Legacy, missing and zero UUID cases retained their reviewed behavior. Returning known evidence allowed exact replay, while a previously unknown UUID or a further device-number change refused."}},{"criterion":"AC05","outcome":"pass","revision":"b7a611ead5a6d1ef6f9602d3fb38d2fd7da8ec2a","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"Archived v1 and v2 journals preserved their original edit sets. The v3 candidate rejects stale approval and replays exact snapshots after origin drift when the journal has no repository approval edit. Approval edits still require the reviewed origin."}},{"criterion":"AC06","outcome":"pass","revision":"b7a611ead5a6d1ef6f9602d3fb38d2fd7da8ec2a","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"Four tests passed on macOS 26.6.2 (25G83), arm64 APFS. The readiness report records the exact device, inode and UUID observations and the simulated recovery conditions."}}]
---

# MASK-0154: Implement durable macOS identity for registered scopes

[RFC-MASK-0027](../../rfcs/RFC-MASK-0027-durable-macos-directory-identity.md) owns AC01–AC06.
RFC_BASE_SHA: a06952a3f114cbeb1b368f732ba57086d2e6a70d
Planned card: MASK-0154.

Implement and verify the owner-selected draft, Git blob `bbc927d55ecf879c51f9e2deecb21fad83d89383`.
Use disposable macOS disk images, fixture MASK homes and local Git remotes.

The owner reopened this card from `975c83ea66acd45d41476d962a4431ce0e76ce04`
to correct two findings. Reproduce both through the CLI, preserve existing
journal recovery, and verify the corrections in disposable fixtures before
closing the card again.

- A rebind interrupted after its first control write becomes unrecoverable if
  the previously recorded volume UUID returns after a reviewed fallback.
- A reviewed project rebind leaves applicable repository approvals bound to
  stale ancestor directory identities.

The owner reopened this card at `bbee6fd692c3b8e3f0a6bfd22c0181e1b9f7f98a`
to restore recovery when the checkout origin changes after a rebind
was interrupted and the reviewed plan included no repository approval edits.
Keep stale approval and recovery checks for reviewed repository boundary edits.

## Acceptance

- AC01: For both a project and a personal scope, ordinary `mask register` and `mask status --check` succeed after device renumbering with durable identity. Previously approved integrations and overrides still apply. Read-only inspection and a no-op produce no identity-only writes.
- AC02: On the same two scopes, a signed fleet upgrade preview followed by its approved apply performs an eligible fixture upgrade. Verify the result on disk and compare the public descriptor, epoch and controller enrollment with their pre-remount values.
- AC03: Exercise a changed canonical path, replacement inode and different volume, including a different UUID with the original path, inode and device number. Ordinary use and signed requests refuse the affected binding before consumer effects. Rebind refuses each known replacement, including when a newer registration disagrees with an older grant.
- AC04: Exercise legacy and unavailable identity in both scopes, including a missing or zero UUID and a previously recorded UUID that becomes unreadable. Demonstrate the table's fallback and review behavior, then restore UUID availability and verify that a conflicting UUID still blocks the grant.
- AC05: Create pre-upgrade registrations and grants with the older CLI in disposable homes. Reproduce an already-rebound registration with a stale fleet binding using the registration-only recovery from before MASK-0152. The current reviewed migration repairs all matching aliases, rejects a stale approval and supports interrupted completion or rollback. Verify ordinary use and signed fleet operation across a subsequent renumbering without another review.
- AC06: Run the native procedure on the candidate and record OS/build, filesystem, exact observations and CLI outcomes. Identify simulated cases and the native events actually observed. Add the operator procedure and results to the repository's recovery and acceptance documentation.

## Verification and execution record

All six criteria originally passed on `424cf04805c5d81ec5810c1c18bbc5f627e994a9`. The
[native report](../../development/readiness-acceptance.md#durable-macos-directory-identity)
records actual APFS observations, signed CLI outcomes and simulated inputs.
The [engineering checkpoint](../../rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md)
records the commands, ownership and reviewed program update from the RFC baseline.

The reopened milestone verified the corrections on
`eb59169b86a09fe9ba19c6f9be6d36a3cb8d8192`. The
[reopen report](../../development/readiness-acceptance.md#reopened-mask-0154)
records the native rerun, exact-byte replay, inherited repository authority and
legacy journal compatibility.

The origin drift follow-up passed on `b7a611ead5a6d1ef6f9602d3fb38d2fd7da8ec2a`.
A registration-only rebind recovered its exact snapshots after an origin
change. The CLI still refused origin drift for a journal that changed a
repository boundary. The report records fixture and native APFS results.
[Follow-up verification](../../development/readiness-acceptance.md#mask-0154-recovery-after-an-origin-change)
