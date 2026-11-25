---
id: "RFC-MASK-0027"
title: "Durable macOS directory identity for registered MASK scopes"
status: "Implementing"
metadata: {"milestone_plan":{"id":"durable-macos-directory-identity","path":"docs/rfcs/plans/durable-macos-directory-identity/milestone-plan.json"}}
---

# Durable macOS directory identity for registered MASK scopes

A macOS remount should preserve a project registration, personal registration and existing fleet grant when MASK can verify the directory's canonical path, inode and filesystem volume UUID. Today an operator may have to approve a rebind for every enrolled scope after a restart.

## What fails today

The field report observed the same canonical directory and inode across a change in `st_dev` from `16777232` to `16777230`. Repairing only the registration left the device's fleet grant bound to the old device number. The next fleet operation reported `fleet.scope_changed`.

MASK-0152 closed at `23ff7a5`. Its implementation at `798415c` extends the reviewed `mask register --rebind` transaction to the matching device-local fleet aliases, including when an earlier rebind already repaired the registration. Ordinary registration still compares the stored device and inode to the directory on disk. Fleet checks the registration first, then compares it with the grant. The public authority descriptor omits local paths and physical identities. [MASK-0152 closeout](plans/fleet-scope-identity-rebind/CHECKPOINT.md) · [Registration check](../../mask_core.py) · [Fleet scope and public authority](../../mask_fleet.py)

## Identifying the containing volume

On Darwin, open the validated canonical directory and use the **same directory descriptor** for `fstat` and `fgetattrlist`. Request `ATTR_CMN_RETURNED_ATTRS` and `ATTR_VOL_INFO | ATTR_VOL_UUID`. Check the result length, the returned UUID attribute bit and the 16-byte, nonzero UUID. XNU resolves a volume-attribute request from a directory vnode to the root of its own mount. This matters for firmlinks between the macOS System and Data volumes. A mount name or a lookup of the startup disk cannot identify every scope. [Apple's getattrlist(2) manual](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/man/man2/getattrlist.2) · [XNU volume attribute lookup](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/vfs/vfs_attrlist.c)

**Observed during drafting** on macOS 26.6.2 (25G83), arm64. Two independently created APFS images each had a directory named `scope`. All three observations below used the same canonical path. Each UUID agreed with `diskutil info -plist` for the mounted device reported by `df -P` for that directory.

| Mounted at the fixture path | `st_dev` | Inode | Volume UUID returned by `fgetattrlist` |
|---|---:|---:|---|
| Image A, first mount | 16777239 | 16 | `bd3437cb-d3c6-4760-9cd2-21416117beb2` |
| Image A, remounted with image B occupying the first device slot | 16777243 | 16 | `bd3437cb-d3c6-4760-9cd2-21416117beb2` |
| Image B mounted in place of A | 16777239 | 16 | `e6990f45-ae69-43b4-8950-36d6ff79d506` |

Image B reproduced *both* numbers from A's first mount. The UUID distinguished them. On the host, `/`, `/System/Volumes/Data` and `/private/tmp` all reported device `16777230`. The temporary directory returned the Data UUID, which differed from the root UUID. These observations cover native filesystem calls and remounts. MASK behavior is specified below for future verification.

## Registration and fleet decisions

Store the observed volume UUID on new macOS registrations and independently bound device-local grants when available. Keep the recorded device number for diagnosis and legacy recovery. Compare each applicable binding against the live observation for its own canonical directory and scope. A registration mismatch reports `project.identity_changed` or `user.identity_changed`. When the registration matches but the grant fails its own check, report `fleet.scope_changed`.

| Stored and observed evidence | Ordinary local and signed fleet behavior |
|---|---|
| Same canonical path, inode and valid volume UUID | Accept across a device-number change. A no-op or preview leaves stored controls and registration generation untouched. |
| Canonical path, inode or a known volume UUID differs | Refuse the old binding, even when the device numbers match. Route replacement through explicit registration and applicable fleet authorization review. A renumbering rebind cannot transfer a grant to a known replacement. |
| Legacy binding without a UUID | Honor its existing exact path/device/inode check. A device change requires reviewed rebind. The operator may also use rebind before the next restart to record the first available UUID. |
| Stored UUID, but the live filesystem cannot supply a usable UUID | Withhold automatic continuity. A reviewed rebind may explicitly approve a fallback bound to the observed canonical path, device and inode. Retain the known UUID and enforce it whenever readable again. A later device change during fallback needs fresh review. |

An unsupported query, absent return bit or zero UUID supplies no volume evidence. Malformed persisted identity is a validation error. Existing non-macOS scopes continue to use their platform's current checks. The comparison assumes the filesystem supplies a persistent, distinct UUID. A byte-for-byte volume clone preserving the UUID and inode cannot be distinguished by this tuple alone.

Use the same rule for root-bound approvals, integration ownership and selection overrides that the scope operation consumes. Observe an approved Git common directory independently, since it may live on another volume. Keep existing link, ownership, revocation and stale-plan checks. The change concerns registered scopes and their grants. Tap-cache identity and dev-link source provenance have separate contracts. [Reviewed rebind controls](../../mask_identity.py) · [State and recovery](../architecture/state-and-recovery.md)

## Migrating existing bindings

Use `mask register --project PATH --rebind --dry-run --json` or `mask register --user --rebind --dry-run --json`. Show the evidence available or missing, each affected alias and the control files to be written. Apply through the same command with `--approve-plan HASH`. A single recoverable transaction migrates the selected registration and its applicable approvals and grants, including a stale grant left by a registration-only rebind. Check each binding for conflicting evidence before changing any of them. Read-only commands cannot enroll an old record into the new comparison.

Preserve the device's public authority descriptor, epoch, controller enrollment, actions, source permissions and scope aliases. Keep physical identity local to the device. A revoked grant stays revoked. Readers, persisted schemas and recovery must handle pre-upgrade records and pending journals through MASK's existing schema-update procedure. [Recovery guide](../guides/recovery.md#device-number-changes-after-restart) · [Schema updates](../guides/installation.md)

For a Git worktree, applicable repository approvals cover its exact `origin`
under a containing boundary. Observe each boundary independently and show the
approval changes and their effect on other checkouts of that repository in the
review. During recovery of a reviewed fallback, use the recorded observations
to derive the exact control snapshots. A returning, previously recorded UUID
permits replay only at the reviewed canonical path, device number and inode.

## Native verification procedure

1. In a temporary directory on macOS, create two independent images with `hdiutil create -size 128m -fs APFS -volname NAME IMAGE.dmg`. Attach A with `hdiutil attach -nobrowse -mountpoint MOUNT IMAGE.dmg`. Create the project and personal directories inside it. Keep disposable MASK controller and device homes outside both images.
2. Register and grant both fixture scopes with supported MASK commands. Record the canonical paths, the inode, device number and UUID from each open directory, and the signed device descriptor and authority epoch. Check the volume UUID against `diskutil info -plist DEVICE`, taking `DEVICE` from `df -P DIRECTORY`.
3. Detach A, attach B at a separate mount point, then remount A at the original path. Repeat the observations and run the local and signed operations below. Record the actual device numbers. A remount that reused the number only verifies UUID repeatability.
4. Repeat at the original path with B and an independently created directory. Also move a directory aside and create another on the same volume to exercise inode replacement. Record JSON results and effects, then detach the fixture images. Use the signed subprocess transport and local Git remotes from the existing fleet tests. [Fleet maintenance fixture](../../tests/test_fleet_maintenance.py)

## Implementation acceptance

- **AC01** — For both a project and a personal scope, ordinary `mask register` and `mask status --check` succeed after device renumbering with durable identity. Previously approved integrations and overrides still apply. Read-only inspection and a no-op produce no identity-only writes.
- **AC02** — On the same two scopes, a signed fleet upgrade preview followed by its approved apply performs an eligible fixture upgrade. Verify the result on disk and compare the public descriptor, epoch and controller enrollment with their pre-remount values.
- **AC03** — Exercise a changed canonical path, replacement inode and different volume, including a different UUID with the original path, inode and device number. Ordinary use and signed requests refuse the affected binding before consumer effects. Rebind refuses each known replacement, including when a newer registration disagrees with an older grant.
- **AC04** — Exercise legacy and unavailable identity in both scopes, including a missing or zero UUID and a previously recorded UUID that becomes unreadable. Demonstrate the table's fallback and review behavior, then restore UUID availability and verify that a conflicting UUID still blocks the grant.
- **AC05** — Create pre-upgrade registrations and grants with the older CLI in disposable homes. Reproduce an already-rebound registration with a stale fleet binding using the registration-only recovery from before MASK-0152. The current reviewed migration repairs all matching aliases, rejects a stale approval and supports interrupted completion or rollback. Verify ordinary use and signed fleet operation across a subsequent renumbering without another review.
- **AC06** — Run the native procedure on the candidate and record OS/build, filesystem, exact observations and CLI outcomes. Identify simulated cases and the native events actually observed. Add the operator procedure and results to the repository's recovery and acceptance documentation.

Closeout: [MASK-0154](../issues/30-in-progress/MASK-0154-durable-macos-directory-identity.md).
