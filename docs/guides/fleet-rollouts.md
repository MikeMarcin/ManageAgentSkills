# Roll out skills across the fleet

Use [fleet enrollment](fleet-enrollment.md) to authorize each device and scope.
Each device needs a compatible MASK program, a registered local scope with a
rollout grant, and either static approval for the same tap identities or a
central tap grant covering the repository and scope.

## Set up the control repository

Choose a dedicated private Git repository. Give the controller permission to
publish to it. MASK uses the existing noninteractive Git credentials for the
supplied transport. Preview the binding, then approve its plan hash.

```sh
mask fleet control configure ssh://git@git.example.com/owner/desired.git --dry-run --json
mask fleet control configure ssh://git@git.example.com/owner/desired.git --approve-plan HASH
```

The controller publishes a signed, linear history to `refs/heads/mask-fleet`.
Plans bind the control head, exact skill resolution, scope and enrolled device
identities. A competing publication or changed tap resolution requires a fresh
preview. Devices added after approval are excluded from that operation.

## Share the signed control history

After [joining the original controller identity](fleet-enrollment.md#share-the-controller-with-a-second-machine),
configure the same repository and control epoch on both controllers. Each
controller uses its existing Git access and its own local approval records.
On the original controller, `mask fleet control show --history --json`
authenticates and reports the current head. Use its operation ID to pin the
primary history already in the repository.

```sh
# Repeat on both controllers before the second controller publishes.
mask fleet control trust-signer --signer-key second.pub --after PRIMARY_OPERATION_ID --dry-run --json
mask fleet control trust-signer --signer-key second.pub --after PRIMARY_OPERATION_ID --approve-plan HASH
```

Use `--after empty` for an empty repository or `--after head` to select
the current authenticated primary head. Compare the previewed signer
fingerprint, admission sequence and digest across controllers. A reader
joining an already mixed history uses the last primary operation before the
first auxiliary signature. A pull runner also needs reviewed history trust
to read mixed signatures and device signer trust to apply auxiliary revisions.

If the original controller temporarily lacks Git access, use `--after observed`
there to review its already-recorded authenticated head. This requires the
original local signing key and a nonempty local observation for that same
channel. Compare its sequence and digest with the other controller's online
preview before approving. The original controller validates the full chain
and the pinned prefix when it next fetches the repository.

New shared-history rollouts freeze each device's name, signing identity and
authority independently of its SSH endpoint. Either controller can deliver
those revisions to its locally enrolled binding. Earlier revisions retain
their original binding checks. If an alternate endpoint blocks delivery of an
earlier revision, start a fresh reviewed rollout. Existing signed history
stays readable and available for observation. A controller without a local
delivery record or shared runner receipt may report an earlier operation as
incomplete until it obtains signed evidence.

To revoke history trust, pick the last independently verified operation that
may include auxiliary signatures. On each reader, preview and approve
`mask fleet control revoke-signer --through OPERATION_ID`. `--through admission`
withdraws acceptance of every auxiliary signature and can be reviewed without
reaching the repository. The stored cutoff pins the exact signed prefix, and
later auxiliary revisions fail verification. Previously accepted revisions
within that prefix stay readable. Review device-side revocation separately to
stop new signed RPC requests on each device. Git write access is managed by
the repository host. A writer that still has repository access can publish a
revision that readers will reject.

## Manage taps centrally

With [central tap delegation](fleet-enrollment.md#delegate-tap-management)
in place, run these commands on the controller.

```sh
mask fleet tap --json
mask fleet tap team https://github.com/your-org/skills.git --dry-run --json
mask fleet tap team https://github.com/your-org/skills.git --approve-plan HASH --json
mask tap fetch team
mask fleet untap team --dry-run --json
```

The default selection is all active enrolled devices. Repeat `--device NAME`
to select a subset. Additions default to ref `main` and package directory
`skills`. Supply `--ref` or `--packages` for a different catalog layout.
Review the exact alias, repository and targets before approving.

An addition also approves the same binding in the controller’s catalog
after at least one device verifies it. A matching local controller tap
is reused with its existing ownership and transport. A conflicting binding
blocks additions. Device-local taps stay independently owned, even if their
repository matches. Each machine continues to choose or pin its own
transport. Tap mutations only change catalogs. Fetch explicitly on the
controller before resolving skills.

Removal requires a fleet-owned, unused tap. A local declaration, lock,
profile or static grant that references the tap blocks removal. A subset
removal retains a separate controller tap for other devices. A same-home
device shares the controller's catalog. A removal across the
active fleet removes an unused fleet-owned controller tap after every selected
device verifies removal. Local controller taps and cached Git data stay in place.

In JSON, inspect `data.complete`, `data.device_results` and
`data.controller_result` after approval. An incomplete operation exits 9.
Retry a lost acknowledgement with the same command and hash. If a device
was offline during preview, review a fresh plan once it returns. Receipts
describe the approved operation. Use `fleet tap` for current catalog state.

## Install a skill

Fetch the approved tap on the controller before reviewing an exact update.
The preview uses the fetched catalog and the frozen enrollment grants.

```sh
mask tap fetch agentskills
mask fleet install code-simplifier --dry-run --json
mask fleet install code-simplifier --approve-plan HASH
```

Bare install selects enrolled active devices and their authorized personal
rollout aliases. Use repeated `--device NAME` options for a subset, or `--project-alias ALIAS`
for preauthorized project mappings. Personal rollout leaves project scopes
alone. The fleet owns a separate contribution. Identical local selections can
share a deployment, and an incompatible locally held version blocks that
device. Removing a fleet contribution preserves an independent local choice.

An unambiguous name from approved taps uses tap mode when no mode was
configured. A GitHub tree URL needs an explicit or configured mode and must
resolve to one package. In copy mode, supply
`--mode copy --into CURATED_TAP` to publish a provenance-bearing copy from an
approved upstream into a separate curated tap with an approved authoring
checkout. The preview shows the exact source ref, parent, package path and
commit to publish. The reviewed commit excludes unrelated authoring changes.
If source publication succeeds and control publication does not, re-preview.
The same exact source commit can be reused while it is still at the approved
ref.

Devices normally acquire the exact commit through their approved Git
transport. Add `--forward` to the preview and approval to permit bounded
package forwarding from the controller. Every source used by the requested
profile must permit forwarding in the device grant.

## Upgrade skills or update the MASK program

```sh
mask tap fetch agentskills
mask fleet upgrade --all --dry-run
mask fleet upgrade --all --approve-plan HASH

mask fleet update --dry-run
mask fleet update --approve-plan HASH
```

Both bare forms select active enrolled devices. Use repeated `--device NAME`
to review a subset. `fleet upgrade` uses the controller's fetched tap catalogs
and explicitly granted scopes. Add `--scope user` or `--project-alias ALIAS` to
narrow the scope. It preserves held versions and existing selections, including
the membership of installed bundles. The existing source, scope and upgrade
grants allow controller-reviewed setup and native-role repairs from those
sources. The preview discloses the exact scripts, inputs, interpreter, roles and
backup/replacements; its hash binds the task signed for device application.
Missing or invalid consumer inputs, ungranted sources and changed observations
block the affected scope. Eligible fleet-owned contributions
advance through the signed desired repository. When the same skill is selected
both locally and by the fleet, the two matching locks can advance together.

Across checkouts with matching starting controls, one eligible attached
checkout commits per repository. Checkouts at its parent receive the exact
commit. Checkouts on another parent receive a cherry-pick with the same control
changes. The bounded transfer covers the control-only commit, and unrelated
staging is preserved. A scope that needs a lock change is blocked if its
controls are dirty or diverged or if it cannot use a canonical commit. When
one of those scopes already matches its own exact candidate, the plan reports
`not_applicable` with reason `fleet.packages_current` and skips the local upgrade,
including repair and any Git changes. Competing default-branch heads prevent
canonical selection. Changed bundle definitions require a reviewed project
upgrade. Personal scopes never commit.

`fleet update` reviews the exact revision advertised by the controller's
approved MASK origin. Each device needs its own program grant for that
repository and an eligible program checkout. The device fast-forwards through
ordinary MASK recovery and reports the exact Git revision in its signed
receipt. Overlapping local changes, diverged history and incompatible program
contracts block the update. `fleet update SOURCE/ID --all-devices --scope user`
retains the existing single fleet-contribution update.

The previews contact enrolled devices over signed SSH. Program previews read
the approved Git origin and can use disposable Git storage to check an exact
candidate. Skill upgrade previews can acquire exact granted content into each
device’s cache/store outside discovery; they report that preparation, never run
setup and never change consumer files. Devices advertise `upgrade_setup: 1` for
this exact task inspection. Upgrade MASK first if that capability is unavailable.
A maintenance retry with the same approved hash resumes the frozen
scope and uses durable receipts. A device that was offline during inspection
needs a fresh preview once it returns. Exit 9 means a requested effect remains
incomplete. Resolve a device's ordinary MASK recovery before retrying. Failed or
interrupted package setup leaves any already committed locks/links in place and
never silently reruns under the same accepted task. Inspect and repair it locally,
then review a new task; an unresolved attempt reports
`fleet.setup_outcome_unknown`. A lost completed receipt is safe to query/retry.

### Check projects against published controls

A machine may have every version it selected and still be missing a skill.
Even with zero changes, inspect `data.project_check`, the groups and every
target in `data.plan`. Without an inventory, coverage and publication are
unknown. The command can see only the grants it inspected. Neither
`data.complete` for the requested effects nor `fleet.packages_current` proves
that all primaries agree.

Keep a private JSON file on the controller. List each project once. Use its
reviewed origin, an absolute controller checkout with that commit already
fetched, the full reviewed default-branch commit and every expected device and
scope alias, including missing grants. Record a reason for each separately
maintained grant. For example, replace the illustrative values below.

```json
{
  "schema_version": 1,
  "projects": [{
    "checkout": "/work/editor",
    "repository": "https://github.com/example/editor.git",
    "revision": "0123456789abcdef0123456789abcdef01234567",
    "primaries": [
      {"device": "desktop", "scope": "editor"},
      {"device": "laptop", "scope": "editor-2"}
    ]
  }],
  "exceptions": [
    {"device": "laptop", "scope": "prototype", "reason": "Separate feature branch with a version hold"}
  ]
}
```

```sh
mask fleet device list --json
mask tap fetch agentskills --json
mask fleet upgrade --all --dry-run --json
mask fleet upgrade --all --inventory projects.json --dry-run --json
```

Inventory mode checks projects without changing their files, Git history or
fleet contributions. Personal scopes still have their usual upgrade plans.
The controller checks the named origin's live default branch, then reads the
reviewed controls from Git objects. It never fetches from a URL supplied by
a device. A missing object needs an ordinary authorized Git fetch. A different
advertised commit needs fresh review. The inventory cannot authorize a device
or discover a checkout omitted from both inventory and grants.

1. Compare the selected IDs, pins, manual contributions, bundle definitions,
   deployed payloads and both control files with every primary. Review unique
   local changes in either direction. An older published lock may omit a valid
   addition. Resolve conflicting choices before adopting either copy.
2. On one authorized checkout based on the published tip, preview
   `mask upgrade --project PATH --dry-run --json`. This includes bundle changes.
   Review additions, removals, setup and replacements. Apply that exact task
   with `--approve-plan HASH` in place of `--dry-run`. Inspect the diff and
   `mask status --project PATH --check --json`. When authorized, commit just
   the reviewed files and publish once through the project's Git workflow.
   Verify the live default branch and record its full revision.
3. Use the project's Git workflow to fast-forward eligible primaries to that
   commit. Stop at overlapping edits, pins, unpublished history or a different
   branch. Preserve the work and resolve it explicitly. For a fresh clone use
   `mask register PATH --dry-run --json`. For an existing installation use
   `mask repair --project PATH --dry-run --json`. Review and apply the returned
   hash, then run status again. These commands restore the published lock.
4. Repeat both previews. Check every publication, coverage row, exception,
   checkout revision, exact declaration and lock match, and local deployment.
   An old peer with no signed readiness evidence cannot establish convergence.
   Check ungranted primaries separately only with direct authority and report
   those results separately. Offline or unlisted scopes, unverified exceptions
   and stale controls leave the inventory check incomplete. Report personal
   readiness separately. Filesystem checks cannot establish host loading.

## Read the results and catch up

```sh
mask fleet operation show OPERATION_ID
mask fleet operation wait OPERATION_ID --timeout 30
mask fleet sync --all
mask fleet remove agentskills/code-simplifier --all-devices --scope user --dry-run
```

A rollout exits 9 when any selected device remains incomplete, even when the
signed intent and some deployments were saved. The operation ID, device rows
and host-loading status remain available. `show` reads historical verified
receipts and known blockers. `wait` queries outstanding receipts for a bounded
time. `sync` sends the newest approved intent for each scope. The default
authorization window for new application is seven days. Approve a fresh
operation to renew a desired revision after that window.

Use `fleet operation cancel OPERATION_ID --dry-run`, then approve its hash to
withdraw future dispatch of that request. An already dispatched apply can
finish, and verified prior effects remain visible. To remove installed content,
review a separate `fleet remove`. A newer revision can supersede a queued one.
Use `fleet operation rollback OPERATION_ID --dry-run` to review publishing that
operation’s exact profiles again as a new revision. The preview includes the
original frozen devices and all selections in those profiles.
If a device reports recovery required, resolve the ordinary local MASK journal
before retrying. Filesystem verification and running agent discovery are
reported separately.

## Optional device-side convergence

Give the device read access to the desired repository and write access to a
separate receipt repository. Give the controller read access to receipts.
Configure the desired and receipt repositories on both sides, using transport
spellings that resolve to the same desired repository identity.

```sh
mask fleet control configure ssh://git@git.example.com/owner/desired.git --receipts ssh://git@git.example.com/owner/receipts.git --dry-run
mask fleet control configure ssh://git@git.example.com/owner/desired.git --receipts ssh://git@git.example.com/owner/receipts.git --approve-plan HASH
mask fleet sync --local
```

Foreground pull verifies the signed latest desired revision, applies only the
granted scopes and publishes a signed device receipt to the separate store.
Each device uses its own Git credentials for exact source acquisition.

`fleet runner enable --dry-run` previews a current-user scheduler entry.
Use the same command with `--approve-plan HASH` to enable it. The default
interval is 300 seconds. `fleet runner status` reports ownership and next
poll, and `fleet runner disable` previews and removes the owned entry with the
same approval flow. The Windows preview binds the absolute signing executable
the task will use. Native qualification exercised launchd and Windows Task
Scheduler in the current user’s session. Foreground sync works without a
schedule. See the [native evidence](../development/fleet-native-acceptance.md#current-user-native-scheduler-qualification)
for the Windows link-traversal distinction across session types.
