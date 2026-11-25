---
schema: "implement-rfc.card.v1"
id: "MASK-0154"
title: "Implement durable macOS identity for registered scopes"
status: "In Progress"
rfcs: ["RFC-MASK-0027"]
depends_on: ["MASK-0152"]
closeout_for: ["RFC-MASK-0027"]
metadata: {"milestone_plan":{"id":"durable-macos-directory-identity","path":"docs/rfcs/plans/durable-macos-directory-identity/milestone-plan.json"}}
---

# MASK-0154: Implement durable macOS identity for registered scopes

[RFC-MASK-0027](../../rfcs/RFC-MASK-0027-durable-macos-directory-identity.md) owns AC01–AC06.
RFC_BASE_SHA: a06952a3f114cbeb1b368f732ba57086d2e6a70d
Planned card: MASK-0154.

Implement and verify the owner-selected draft, Git blob `bbc927d55ecf879c51f9e2deecb21fad83d89383`.
Use disposable macOS disk images, fixture MASK homes and local Git remotes.

## Acceptance

- AC01: For both a project and a personal scope, ordinary `mask register` and `mask status --check` succeed after device renumbering with durable identity. Previously approved integrations and overrides still apply. Read-only inspection and a no-op produce no identity-only writes.
- AC02: On the same two scopes, a signed fleet upgrade preview followed by its approved apply performs an eligible fixture upgrade. Verify the result on disk and compare the public descriptor, epoch and controller enrollment with their pre-remount values.
- AC03: Exercise a changed canonical path, replacement inode and different volume, including a different UUID with the original path, inode and device number. Ordinary use and signed requests refuse the affected binding before consumer effects. Rebind refuses each known replacement, including when a newer registration disagrees with an older grant.
- AC04: Exercise legacy and unavailable identity in both scopes, including a missing or zero UUID and a previously recorded UUID that becomes unreadable. Demonstrate the table's fallback and review behavior, then restore UUID availability and verify that a conflicting UUID still blocks the grant.
- AC05: Create pre-upgrade registrations and grants with the older CLI in disposable homes. Reproduce an already-rebound registration with a stale fleet binding using the registration-only recovery from before MASK-0152. The current reviewed migration repairs all matching aliases, rejects a stale approval and supports interrupted completion or rollback. Verify ordinary use and signed fleet operation across a subsequent renumbering without another review.
- AC06: Run the native procedure on the candidate and record OS/build, filesystem, exact observations and CLI outcomes. Identify simulated cases and the native events actually observed. Add the operator procedure and results to the repository's recovery and acceptance documentation.
