---
schema: "implement-rfc.card.v1"
id: "MASK-0154"
title: "Implement durable macOS identity for registered scopes"
status: "In Progress"
rfcs: ["RFC-MASK-0027"]
depends_on: ["MASK-0152"]
closeout_for: ["RFC-MASK-0027"]
metadata: {"milestone_plan":{"id":"durable-macos-directory-identity","path":"docs/rfcs/plans/durable-macos-directory-identity/milestone-plan.json"}}
acceptance: [{"criterion":"AC01","outcome":"pass","revision":"424cf04805c5d81ec5810c1c18bbc5f627e994a9","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"Both native scopes stayed ready across an APFS device-number change. The separate Git common directory renumbered independently. Existing integration ownership and overrides applied, and inspection and registration preserved exact control and lock bytes."}},{"criterion":"AC02","outcome":"pass","revision":"424cf04805c5d81ec5810c1c18bbc5f627e994a9","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"An approved signed fleet upgrade applied both scope locks and deployed bytes. The signed public device descriptor, epoch 2 and controller enrollment matched their pre-remount values."}},{"criterion":"AC03","outcome":"pass","revision":"424cf04805c5d81ec5810c1c18bbc5f627e994a9","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"Moved canonical directory, replacement inode and different UUID with reused device and inode refused ordinary and signed operations. Both new registrations on the replacement volume remained blocked by the old fleet grants."}},{"criterion":"AC04","outcome":"pass","revision":"424cf04805c5d81ec5810c1c18bbc5f627e994a9","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"Both scopes accepted precise legacy bindings. Simulated absent and zero UUIDs required reviewed durable fallback, which retained the UUID and rejected a later renumbering without readable volume evidence. A known replacement UUID still blocked the original grants."}},{"criterion":"AC05","outcome":"pass","revision":"424cf04805c5d81ec5810c1c18bbc5f627e994a9","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"An archived CLI created both legacy registrations and four aliases. Its v1 journal completed, exposing the stale personal grant. Current migration rejected a stale approval and restored exact bytes after interrupted completion and rollback. Subsequent native renumbering preserved signed upgrade."}},{"criterion":"AC06","outcome":"pass","revision":"424cf04805c5d81ec5810c1c18bbc5f627e994a9","evidence":{"kind":"artifact","path":"docs/rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md","detail":"The native macOS 26.6.2 arm64 APFS procedure passed with exact inode, device and UUID results. Recovery guidance and acceptance distinguish simulated unavailability and process exits from actual remounts and replacements."}}]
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

## Acceptance

- AC01: For both a project and a personal scope, ordinary `mask register` and `mask status --check` succeed after device renumbering with durable identity. Previously approved integrations and overrides still apply. Read-only inspection and a no-op produce no identity-only writes.
- AC02: On the same two scopes, a signed fleet upgrade preview followed by its approved apply performs an eligible fixture upgrade. Verify the result on disk and compare the public descriptor, epoch and controller enrollment with their pre-remount values.
- AC03: Exercise a changed canonical path, replacement inode and different volume, including a different UUID with the original path, inode and device number. Ordinary use and signed requests refuse the affected binding before consumer effects. Rebind refuses each known replacement, including when a newer registration disagrees with an older grant.
- AC04: Exercise legacy and unavailable identity in both scopes, including a missing or zero UUID and a previously recorded UUID that becomes unreadable. Demonstrate the table's fallback and review behavior, then restore UUID availability and verify that a conflicting UUID still blocks the grant.
- AC05: Create pre-upgrade registrations and grants with the older CLI in disposable homes. Reproduce an already-rebound registration with a stale fleet binding using the registration-only recovery from before MASK-0152. The current reviewed migration repairs all matching aliases, rejects a stale approval and supports interrupted completion or rollback. Verify ordinary use and signed fleet operation across a subsequent renumbering without another review.
- AC06: Run the native procedure on the candidate and record OS/build, filesystem, exact observations and CLI outcomes. Identify simulated cases and the native events actually observed. Add the operator procedure and results to the repository's recovery and acceptance documentation.

## Verification and execution record

All six criteria passed on `424cf04805c5d81ec5810c1c18bbc5f627e994a9`. The
[native report](../../development/readiness-acceptance.md#durable-macos-directory-identity)
records actual APFS observations, signed CLI outcomes and simulated inputs.
The [engineering checkpoint](../../rfcs/plans/durable-macos-directory-identity/CHECKPOINT.md)
records the commands, ownership and reviewed program update from the RFC baseline.
