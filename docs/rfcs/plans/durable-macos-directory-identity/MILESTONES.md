# Milestones

> Generated from `milestone-plan.json`; edit the JSON, not this view.

Plan: **durable-macos-directory-identity** · Coverage: **complete**

These are integration outcomes, not compulsory agent-launch boundaries.

## durable-macos-directory-identity

Registered project and personal scopes keep their bindings across a native APFS remount under existing signed fleet authority.

**Work:** `MASK-0154`

**Prerequisites:** None

**Completion:**

- AC01. For both a project and a personal scope, ordinary `mask register` and `mask status --check` succeed after device renumbering with durable identity. Previously approved integrations and overrides still apply. Read-only inspection and a no-op produce no identity-only writes.
- AC02. On the same two scopes, a signed fleet upgrade preview followed by its approved apply performs an eligible fixture upgrade. Verify the result on disk and compare the public descriptor, epoch and controller enrollment with their pre-remount values.
- AC03. Exercise a changed canonical path, replacement inode and different volume, including a different UUID with the original path, inode and device number. Ordinary use and signed requests refuse the affected binding before consumer effects. Rebind refuses each known replacement, including when a newer registration disagrees with an older grant.
- AC04. Exercise legacy and unavailable identity in both scopes, including a missing or zero UUID and a previously recorded UUID that becomes unreadable. Demonstrate the table's fallback and review behavior, then restore UUID availability and verify that a conflicting UUID still blocks the grant.
- AC05. Create pre-upgrade registrations and grants with the older CLI in disposable homes. Reproduce an already-rebound registration with a stale fleet binding using the registration-only recovery from before MASK-0152. The current reviewed migration repairs all matching aliases, rejects a stale approval and supports interrupted completion or rollback. Verify ordinary use and signed fleet operation across a subsequent renumbering without another review.
- AC06. Run the native procedure on the candidate and record OS/build, filesystem, exact observations and CLI outcomes. Identify simulated cases and the native events actually observed. Add the operator procedure and results to the repository's recovery and acceptance documentation.

**Boundary:** One milestone, on main. Disposable fixture homes, native images and local Git remotes. Local commits only.
