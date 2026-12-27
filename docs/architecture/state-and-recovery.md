# Local state and recovery data

The public API is the CLI, not these internal files. This page describes the current tap-model serialization under `MASK_HOME` (RFC-MASK-0021). No agent hand-edits it during ordinary management. The schema files named below document the closed JSON shapes; runtime validation is stricter (canonical roots, digests, recomputed paths, source approval).

## config.json

`schemas/machine-v3.schema.json`. Version 3 holds `default_targets`, `git_timeout_seconds` and `sources`, 0 to 256 taps keyed by alias. A tap entry records `repository` (a normalized, credential-free identity), `transport`, `cache`, `ref`, `packages`, `authoring` and the optional `line_endings`: `exact`, or `autocrlf` from `tap --autocrlf`. An entry without `line_endings` keeps exact bytes. `authoring` is null or the tap's authoring checkout, which `tap publish`, `skill dev-link` and curated imports use; it is never an ordinary link target. A bootstrapping `tap` write an empty catalog.

## state.json

`schemas/state.schema.json` selects `state-v1`, `state-v2` or `state-v3.schema.json`. A bootstrapping `tap` write the empty version 1 registry; storing the first pinned or dev-link record writes version 3.

- The registry holds `generation`, `projects` keyed by canonical root, `user` (the personal-scope record or null) and `launchers` (owned launcher path to program root, interpreter and content digest; not a command list loaded from a project).
- A current consumer record has `mode` `pinned` or `dev-link`, `root`, `root_identity`, `last_manifest` (its v2 declaration, `project-v2.schema.json`) with `last_manifest_digest`, `last_lock` (`lock-v1.schema.json`), `last_source_revision` null and optional `native_roles` (owned role files with their SHA-256).
- `links` maps each agent-relative path to `skill`, `target`, the exact owned `link_text` and `resolution`, the lock row it deploys. The link text names `MASK_HOME/store/v1/<payload hex>/payload/<id>`; on native Windows it is the extended `\\?\` spelling that readlink returns.
- A `dev-link` record adds `dev_links` and a per-link `dev` binding (source, ID, authoring root and its directory identity, package path). New and re-linked bindings record the durable identity described below; older bindings hold the device number and inode. Only an explicit `skill dev-link` produces a link text into an authoring checkout.

Root identity is an available-platform consistency check. A replacement directory occupying the same path needs separate authorization. Validate each registry key against its canonical root and recompute each relative link path from its agent and skill; the on-disk link's raw value must still agree before unlink. Desired links derive from the live declaration and lock, not the cached `last_manifest`. A true no-op does not increment `generation` or rewrite cached fields, and read-only inspections write nothing.

## Setup approvals

`MASK_HOME/approved-setup/<identity hex>.json` records one explicitly approved setup action of one exact package: `coordinate`, `package_sha256`, `action`, `entrypoint`, `parameters` and `timeout_seconds`, whose digest is the file name, plus `payload_digest` and `approved_root` for cleanup and inspection. A record is written under the writer lock after complete publication or by an approved `--reuse-setup` grant, never by a reused run or by recovery. A damaged record gives no authority, and a fresh approval replaces it.

`integration.json` holds the grants. A linked-worktree approval may carry `reusable_setup`, a map from package coordinate to sorted action IDs. A record without a grant, or a grant without a record, runs nothing.

## Caches and store

- `MASK_HOME/sources/<alias>-<digest prefix>.git` is one bare Git cache per tap, marked by `mask-source.json`. `tap` never fetches; `install`, `upgrade` and `tap fetch` acquire into it.
- `MASK_HOME/store/v1/<payload hex>/` holds `manifest.json` (`schemas/artifact-v1.schema.json`) and `payload/<id>`: content-addressed payloads, verified before reuse and shared by identical content.

Cache and store writes are MASK-owned preparation effects made before a journal exists. They are reported (`preparation`, `retained_directories` and the `retained_preparation` summary) and retained: neither a failed operation nor `recover --rollback` removes them, and nothing prunes them. They are not a consumer transaction: a command that refuses after preparation but before any consumer effect reports `transaction: not_started`, and nothing needs recovery. A plan whose store artifact is still absent reads the exact locked bytes from the tap cache instead, without fetching or writing.

## pending.json

`schemas/pending.schema.json` selects `pending-v1`, `pending-v2` or `pending-v3.schema.json`, or `pending-integration-v3.schema.json` for `integration.enable` and `integration.disable`. A journal records `operation`, `phase`, `base_generation`, the `selected` canonical roots, `links` (root, relative path, skill, target agent, exact `before` and `after` link text or null), `manifests`, `before_state` and `after_state` with their exact UTF-8 text, the planned `config` and the `directories` it may create. A journal that touches a pinned consumer is version 3. It adds `pinned` (the observed consumer workspaces and the exact `config.json`, `integration.json` and selection-policy text) and typed `files`, each with exact before and after text or null: `project_declaration`, `project_lock`, `user_declaration`, `user_lock` and `selection_policy`. Other extensions record readiness controls, native roles, staged setup and retired-file repair. The only Git intent is `update` of this program's own checkout (`git.scope` `program`). A journal never contains credentials, script bodies to execute, arbitrary command lines or a copy of source history.

The intent is written before the first effect. Recovery validates the whole intent against the fixed adapters, the selected registered roots and the current filesystem before any effect; no journal path is blindly trusted.

**`upgrade`.** `upgrade` fetches each referenced tap once under the writer lock and materializes store payloads before it writes its journal. One `upgrade` journal then carries the lock and link changes of every applied consumer. It recovers like any pinned journal, and the fetched objects and payloads stay.

Finish pending recovery with this program before switching program revisions; a previous program does not recover this program's journals (see the [CLI contract](cli-contract.md#integrations-and-advanced-controls)).

## Recovery invariants

Before-state records whether each leaf was absent or the exact previous owned link; after-state records the intended value or absence. Unlink and replacement require exact raw equality with a recorded value. A link created immediately before process death may exist before a completion marker is saved. Recovery uses the bounded creation intent plus the unchanged planned value, under the cooperative-writer and OS-lock model (`operation.lock`), to complete or roll back only that operation. A hostile same-user process can forge state or recreate an identical path; MASK does not claim to defeat that adversary.

If an existing file or directory or a mismatching symlink appears, recovery refuses and preserves it. An old link is recreated only in an absent destination. Declaration, lock, configuration and registry text is replaced only while the current bytes still match a recorded side. The journal is preserved whenever safe completion cannot be established. Recovery never resets a Git checkout.

A staged setup journal whose only remaining effects are one skill's native roles,
their lock and matching registry ownership is independent of checkout HEAD and
index movement. Recovery permits that metadata movement while checking exact
setup inputs, declaration/lock bytes, physical and Git roots, authority, artifacts,
destinations and registry text. Journals with link, selection, control, development,
program or other effects keep the original Git observations. This exception never
authorizes a script rerun or a changed generated file.

## Failure boundaries

Tests inject process exit at these points and check completion and rollback where supported:
- after the intent write;
- after an owned unlink, and after link creation;
- after declaration, lock or configuration replacement but before state;
- after state replacement but before journal cleanup;
- after a program Git advance but before project effects;
- after parent or leaf replacement by a cooperative external writer.

An exception-injection test does not establish operating-system power-loss durability.

## Device-number changes after restart

A registered macOS scope records its canonical path and inode with the
containing volume UUID when available. The observation takes both `fstat` and
`fgetattrlist` from one open directory descriptor. The volume UUID comes from
the directory's own mount, including on the Data side of a firmlink. Device
numbers remain in the record for diagnosis, legacy continuity and reviewed
fallback. Legacy records use the exact canonical path, device and inode.

The live observation must satisfy the registration and each applicable fleet
binding independently. A registration mismatch reports `project.identity_changed`
or `user.identity_changed`. A grant mismatch after registration succeeds reports
`fleet.scope_changed`. Root-bound readiness approvals, installed integrations
and compatibility overrides apply the same comparison. A separately approved
Git common directory has its own path and observation. Tap caches retain their
existing identity check. Development-link provenance compares its authoring root
with the same rule (MASK-0155). A binding that `skill dev-link` or `unregister`
replaces is checked with the reviewed rebind rule instead, in planning and in
recovery: the inode and package path must match and a known volume UUID must not
conflict.

Ordinary task plans preserve the exact registered binding. A no-op preserves
the generation and control bytes. The device's public authority descriptor
excludes local physical evidence. An independently authorized new fleet alias
observes its directory even when its registration predates UUID support.

Reviewed rebind checks the canonical path, inode and any recorded UUID before
deriving a control transition. During UUID unavailability, the explicit fallback
stores the reviewed device number plus `device_fallback: true` and retains the
UUID. A readable UUID always takes precedence. A cloned volume duplicating
both UUID and inode cannot be distinguished through this evidence. Active grants
with a matching canonical root and scope migrate in the same transaction. The
public descriptor, epoch, aliases, source permissions and revocation remain
stable. See the [operator procedure](../guides/recovery.md#device-number-changes-after-restart).

The `directory.rebind` v3 journal binds directory observations, the matching
approved repository when applicable, and exact before/after bytes for the
fixed local controls. Repository boundaries use their own observations.
Recovery derives the permitted transition from the journal evidence, then
checks the live evidence separately before restoring either side. If the
journal changes a repository approval, recovery also requires the reviewed
origin. Otherwise, origin changes leave the reviewed control snapshots eligible
for replay. A previously known UUID can return during fallback recovery if the
canonical path, device number and inode still match. The reader preserves the
original boundary selection for v2 journals and the original legacy transition
for v1 journals, including those created before fleet alias migration. Ordinary
pinned journals preserve each binding with their existing workspace and
ownership guards.
