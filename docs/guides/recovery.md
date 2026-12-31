# Recovery, cleanup and retirement

If an interrupted setup blocks another command, run:

```sh
mask repair
```

MASK names the interrupted setup's location, which may be a different checkout
from the one you are in. It offers to finish publishing validated role files, or
roll back an attempt whose outputs were never validated. Review and confirm that
specific recovery. The command stops after recovery; retry your original command
or run `repair` again to check readiness. Earlier committed links or setup groups
remain committed. Package script side effects are unknown and are not rolled back.

For automation, preview and approve the exact recovery:

```sh
mask repair --dry-run --json
mask repair --approve-plan RETURNED_HASH --json
```

`mask recover` (also `mask recover --inspect`) is advanced, read-only inspection.
Non-setup operations still require explicit advanced recovery: inspect first, then
preview `mask recover --complete --dry-run` or `mask recover --rollback --dry-run`.
Remove `--dry-run` to apply the chosen direction when its checks pass.

Recovery validates current bytes, physical roots, source identity and control
snapshots. Changed inputs, controls or destination files block recovery and are
preserved. For an already validated, role-only setup publication, committing
unrelated work or unchanged declaration/lock files does not block recovery: Git
HEAD and index may advance while the exact generation inputs and all other guards
must still match. Broader operations retain their Git guards. Recovery never
reruns a setup script.

Rolling back a checkout's first registration also works after its branch, index,
declaration or lock changes, for example when a new worktree switches branches while
its registration is still running. The rollback only removes links and discovery
manifests that MASK created, and only while they still hold the bytes MASK wrote.
It refuses if the current branch tracks one of those paths or a merge or rebase is
unfinished. Completion still requires the original branch and controls.

Rollback of a newly introduced development link may proceed after its mutable
package bytes change, because it restores the previous pinned link rather than
using those bytes. Source identity, checkout observations, destination links and
controls must still match. Completion and development bindings that rollback
keeps or restores retain their full source-byte checks.

Old journal versions remain readable even though old public command spellings have
retired. Program self-update preserves protocol/schema compatibility checks; a
breaking program transition needs an explicitly reviewed checkout update.

An interrupted `mask update` recovers its program checkout without resetting Git.
Uncommitted changes that the fast-forward does not touch never block recovery.
`recover --complete` refuses with `source.dirty` and `blocking_paths` only when
local changes touch files the update changes. `recover --rollback` never moves the
checkout, so local changes never block it. When the update ran with `--stash`, the
journal records the stash message and, once Git made it, its commit. `mask recover`
reports that stash and `git stash show -p <id>` in every mode. Recovery never pops,
applies or drops it.

## Reclaim unused storage

```sh
mask cleanup --dry-run --json
mask cleanup --approve-plan RETURNED_HASH --json
```

Cleanup lists exact paths and reclaimable bytes. It removes verified unused payloads,
unused owned tap caches, disposable backups, remembered setup approvals whose package
is neither locked nor stored, and recognized retired generated files.
There is no age-only backup retention policy and no automatic cleanup after upgrade.

Current declarations/locks, referenced versions, in-use native-role locks and pending
recovery protect their data. Unavailable registered roots prevent unsafe assumptions
about references. Modified backups, unknown files, links and unverifiable staging
are preserved and reported. A persistent lifecycle lock excludes cleanup throughout
another operation's preparation and publication. The existence of `operation.lock`
or `lifecycle.lock` does not mean it is stale; neither file is deleted by cleanup.

## Stop managing a checkout

```sh
mask unregister
mask unregister /path/to/checkout
mask unregister --user
```

Unregister removes unchanged owned deployment and the registration, preserving the
declaration and version lock. `--keep-links` explicitly leaves links in place and
abandons ownership. `workspace forget PATH --expect-identity VALUE` is the narrower
retirement operation for a removed Git worktree: it verifies the recorded identity
and absence from the original worktree list, without pruning unavailable roots.

To remove MASK itself, first disable its integrations and unregister consumers you
intend to retire, then preview `mask self uninstall --dry-run`. Self-uninstall removes
only unchanged launchers that MASK owns, preserves the program checkout and remaining
data, and reports what remains. Cleanup never deletes arbitrary consumer directories.

## Device-number changes after restart

On macOS, an unchanged canonical directory path, inode and APFS volume UUID
keep a registered scope usable when a restart changes its device number.
Run `mask status --check` for the scope to confirm readiness. Ordinary use keeps
the recorded identity and registration generation. Registrations and fleet
grants created by older versions require the original device number until you
review their migration. You can record the available UUID before a restart.

Preview and approve one scope at a time on the device:

```sh
mask register --project /path/to/project --rebind --dry-run --json
mask register --project /path/to/project --rebind --approve-plan sha256:HASH_FROM_PREVIEW
mask register --user --rebind --dry-run --json
mask register --user --rebind --approve-plan sha256:HASH_FROM_PREVIEW
```

Check `data.observations` for the observed inode, device number and volume UUID
of the root, any approved Git common directory and any matching repository
approval boundary. A null UUID indicates unavailable volume evidence. Check
`data.files` for affected controls, `data.fleet_scopes` for affected aliases
and `data.repository_boundaries` for repository approvals whose directory
identity will change. Both approval lists show before and after identities.
In a terminal, `mask register --rebind` offers the same review with a default of
no. Take a fresh preview after applying the previous scope because registrations
and aliases share control files.

For a Git worktree, rebind includes existing repository approvals for its
`origin` when their boundary contains the checkout. MASK observes each boundary
at its own path. Updating that approval can also restore readiness authority
for other checkouts of the same repository under the same boundary.

If a known UUID is temporarily unavailable, automatic continuity pauses unless
you have already approved fallback for the current device number. After
confirming the directory yourself, review rebind to authorize a device-and-inode
fallback. The known UUID remains recorded and governs as soon as it is readable.
A further device-number change with the UUID still unavailable requires a
fresh review. A changed canonical path, inode or known UUID refuses rebind,
including when a replacement was registered separately. Review new fleet
authorization if you intend to grant access to a replacement scope.

If an earlier rebind recovered the local registration and the controller still
reports `fleet.scope_changed`, review the same scope again on the device. The
plan can migrate matching stale aliases under the current epoch and enrollment.
Afterward, run `mask status --check` on the device and preview the fleet upgrade
again on the controller. Rebind updates identity controls only.

If rebind stops partway through, use `mask recover --inspect` followed by
`mask recover --complete` or `mask recover --rollback`. Recovery verifies the
reviewed directory evidence and control snapshots. If the known UUID becomes
readable during fallback recovery, the reviewed canonical path, device number
and inode must still match. Recovery refuses a different UUID or a UUID with
no prior evidence and preserves the pending operation. Missing scopes can be
explicitly retired with `unregister --keep-links`, which abandons MASK's ownership
while preserving the existing content. See the
[native qualification results](../development/readiness-acceptance.md#durable-macos-directory-identity).

### Development links

A development link records its authoring checkout's directory identity. Links
created or re-linked by this version record the volume UUID on macOS and keep
working when a restart changes the device number. A link from an older version
holds only the device number and inode. After a renumbering, `mask status
--check` and other commands for that scope refuse it with
`source.identity_mismatch`. The error names the coordinate and the recorded and
observed identity and package path. `rebindable` is true when the directory
matches except for its device number or unavailable volume evidence.

Review one of two exits. Return the skill to its pinned payload:

```sh
mask skill dev-link SOURCE/ID --project /path/to/project --to-pinned --dry-run --json
mask skill dev-link SOURCE/ID --project /path/to/project --to-pinned --approve-plan sha256:HASH_FROM_PREVIEW
```

Or re-link it to the same approved authoring checkout, which records the
durable identity:

```sh
mask skill dev-link SOURCE/ID --project /path/to/project --authoring-root /path/to/checkout --dry-run --json
mask skill dev-link SOURCE/ID --project /path/to/project --authoring-root /path/to/checkout --approve-plan sha256:HASH_FROM_PREVIEW
```

Both check the binding they replace with the rebind rule above: the canonical
path, inode and package path must match, and a known volume UUID must not
conflict. A replaced checkout refuses both. Recovery of an interrupted operation
and `unregister`, which retires a scope's links, apply the same rule.
