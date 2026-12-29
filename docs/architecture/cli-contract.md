# MASK 0.3 CLI contract

The public result protocol is **v2**. The program is a local Python CLI with
approved Git taps, immutable payload storage and project/personal declarations.
Skills are passive data unless the user approves a declared setup action.

## Commands and scope

| Bucket | Commands | Default target |
|---|---|---|
| Shared resources | `tap`, `untap`, `update`, `cleanup` | Program, approved catalog and storage |
| Catalog browsing | `search [QUERY]`, `info SKILL` | Fetched shared tap catalogs |
| Named bundles | `bundle list [--source SOURCE]`, `bundle show SOURCE/NAME`, `bundle install SOURCE/NAME [--replace]`, `bundle upgrade SOURCE/NAME`, `bundle uninstall SOURCE/NAME` | Browsing: shared catalogs; mutation: current checkout |
| Enrollment | `register [PATH]`, `unregister [PATH]` | Current checkout |
| Selection | `install SKILL ...`, `uninstall SKILL ...`, `list`, `pin SKILL`, `unpin SKILL` | Current checkout |
| Maintenance | `upgrade [SKILL ...]`, `repair`, `status` | Current checkout |
| Fleet device transport | `fleet controller`, `fleet device`, `fleet ping`, `fleet capability` | Explicit enrolled peer or the active local fleet |
| Fleet catalog | `fleet tap [NAME URL]`, `fleet untap NAME` | Fleet-owned taps on all active peers or repeated `--device NAME` |
| Fleet rollout | `fleet install`, `fleet update SOURCE/ID`, `fleet remove`, `fleet sync`, `fleet operation` | Frozen enrolled devices and an authorized personal or mapped project scope |
| Fleet maintenance | `fleet upgrade [--all] [--inventory FILE]`, `fleet update` | Explicitly authorized skill scopes or the separately granted MASK program origin |
| Fleet convergence | `fleet control`, `fleet sync --local`, `fleet runner` | Explicit desired repository, optional separate receipt repository and current-user schedule |
| Advanced recovery | `recover`, `recover --complete`, `recover --rollback` | The machine's one pending operation; bare `recover` only inspects |

A checkout is the project root discovered within the current Git worktree.
Linked worktrees are independent registrations. `--project PATH` selects another
root; `--user` selects personal skills. No checkout means an explicit target is
required. Personal skills never join an implicit checkout mutation.

`upgrade`, `repair`, `status` and `list` accept `--all` for every registered checkout
plus personal skills. The three scope selectors are mutually exclusive. `pin` and
`unpin` use `--all` as an alternative to SKILL: all skills in the current checkout,
or all personal skills with `--user`. Bare `mask` is `status`.

## Complete tasks

`register` creates an empty declaration when necessary, enrolls the selected root,
restores existing locked versions and completes declared setup. A fresh worktree
needs only `mask register`. Durable macOS registrations and grants remain valid
across a device-number change when the canonical path, inode and volume UUID
match. `register --rebind` reviews legacy migration or temporary UUID
unavailability for an existing directory. Its preview lists the observations,
controls and matching fleet aliases. See the
[recovery procedure](../guides/recovery.md#device-number-changes-after-restart).
Registration and repair can complete a lock when removing just the new bindings
from the declaration reproduces the previous selection digest. Existing rows keep
their exact versions. Other mismatches refuse with `lock.stale` before review.
A registered scope needs its declaration. Restore a missing lock before
repairing existing moving selectors. A held skill with no lock row requires an
exact commit selector, including on first registration.
`install` can enroll a checkout automatically.

`install` and `uninstall` change membership incrementally and reconcile deployment.
`unregister` removes unchanged managed deployment and registration while retaining
project declarations and lock files; `--keep-links` explicitly abandons ownership.

`pin` marks a selected binding with `pinned: true` in declaration v2 and preserves
its existing locked resolution and selector. `unpin` removes that hold without
changing the resolution. Upgrade resolves only eligible unheld selections; held
skills still receive missing links, static roles and consented generated setup.

`repair` restores the declared pinned state. If a setup publication is pending,
it first reviews that operation at its recorded location, regardless of the current
checkout or scope selector. It completes validated publication or rolls back an
unvalidated attempt through the usual prompt or preview/hash approval. Recovery
ends that invocation; the caller can then retry the original command. Other pending
operation types require advanced inspection and an explicit recovery direction.
`upgrade` resolves newer allowed
versions then makes the selected installations ready, even when versions do not
change. Missing required inputs are diagnosed before consumer mutation.

`status --all` reports readiness for each root and an aggregate result. A missing
link can fail `--check` while other roots remain ready. A pending machine operation
blocks readiness across scopes. `list` reports observable links individually even
when a collision blocks the plan. An unobservable target can report `unknown`.

## Optional upgrade commits

`upgrade --commit` authorizes local commits of each selected project's final
`.mask.json` and `.mask.lock.json` files that differ from HEAD, including existing
uncommitted changes. Commit-only work sets `would_change`; an actual created commit
sets `changed`. Unrelated index entries and working files are preserved. The option
has no persistent default, extra commit prompt, push, setup-output inclusion or
personal-control commit. `--user --commit` returns exit 2 before refresh or effects.
Normal Git hooks, identity and signing use the configured Git timeout.

Commit eligibility and observations bind the task preview before consumer effects.
Commits run only after activation, setup and readiness succeed, outside the MASK
filesystem transaction and recovery journal. Ineligible scoped candidates return
`upgrade.commit_ineligible` (exit 4); commit failures return `upgrade.commit_failed`
(exit 5), preserving applied upgrades. Aggregate blocking and Git failures return
`upgrade.incomplete` (exit 4) while retaining successful project commits.

With the option, `data.commits` contains one row per selected consumer: `root`,
`scope`, `status`, `paths`, `included_existing_changes`, `message`, `before_head`,
`after_head`, `commit` and nullable structured `error`. Git IDs can be null. Statuses
are `planned`, `not_needed`, `not_applicable`, `blocked`, `not_attempted`, `committed`,
`failed`, `unknown` and `uncommitted`. An observed commit remains visible even when Git errors or
post-commit checks fail. `transaction` continues to describe filesystem effects.

## Repository groups

`upgrade --all` groups registered projects that share a Git common directory or a
normalized `origin` fetch URL, upgrades one canonical checkout per group and lets the
others adopt its exact controls. `--independent` (valid only with `--all`) disables
grouping. `data.groups` lists `identity`, `canonical`, `reason` and `members`, each
with `root`, `branch`, `detached`, `head`, `action` and `reason`. With `--commit`, a
member's commit row adds `canonical`, `propagation` (`fast_forward` or
`cherry_pick`), `detached` and, after success, `canonical_commit` and
`detached_only`. Members that fall back to an independent upgrade report
`uncommitted` with a `reason`. `upgrade.group_ambiguous` and
`upgrade.canonical_blocked` block a group's members; `upgrade.canonical_commit_missing`
reports a member that could not receive a commit. The plan hash binds the groups.
See [one upgrade per repository](../guides/sources-and-updates.md#one-upgrade-per-repository).

## Review and JSON

The task pipeline is resolve, inspect, review, prepare, apply, verify. A single
review includes every required package setup action and exact native-role backup
and replacement. It binds consumer controls, root identities, locked content,
setup scripts/inputs/interpreter and observed replacement bytes. No declaration,
lock, registration or deployment changes occur before approval. Cache preparation
may remain after refusal and is reported separately.

For a source checkout with a previous linked-worktree role approval,
`register`, `repair` and `upgrade` can include `integration.refresh_roles`
in `data.review.actions` alongside setup. The plan binds the existing
approval, new inputs, exact expected role set and lock. Only a matching
verified publication updates that approval. Applied refreshes appear in
`actions`, and a differing output leaves the previous approval intact with
an `integration.refresh_skipped` warning. Automatic events never refresh
approvals or the versions remembered below. A blocked event can report `data.role_reuse_mismatches` with the
source root, coordinate, differing fields and changed input paths.

An explicitly approved setup action that publishes completely is remembered on this
device by package coordinate, package digest, action ID, entrypoint, parameters and
timeout. Failed, declined, partial, reused and development-link setup is not. A
record that cannot be saved adds a `setup.approval_not_recorded` warning.
`integration approve --linked-worktrees --reuse-setup SKILL` grants linked worktrees
use of those records for the actions the source's locked package declares. It needs
the preview's plan hash and also records the current package. `data.reusable_setup`
and `data.setup_reuse_terms` disclose the grant. `integration inspect` returns
`reusable_setup` and `approved_setup`.

With a grant, `integration run --event worktree-setup` can run remembered setup. The
row in `data.setup.actions` has `granted_by: reused-approval`, and
`data.reused_setup` lists `root`, `coordinate`, `action`, `package_sha256`, `record`,
`source_root` and `approved_root`. The grant, record, inputs, destinations and package
are checked again just before launch; a difference is `plan.stale`. A dry run reports
the row as `would_run`. When reuse is not possible, the event keeps exit 4 and
`next_action`, and `data.setup_reuse_refusals` adds `root`, `coordinate`, `reason` and
`message`, with `paths`, `actions` or `package_sha256` where relevant. Reasons are
listed in the [readiness guide](../guides/readiness-and-integrations.md#reuse-approved-setup).

Ordinary owned effects need no prompt. Local `--dry-run` never fetches, writes
or runs setup. Fleet previews may contact enrolled peers/Git and retain exact
granted content in device caches/stores outside discovery, as reported in the
plan; they never change consumer files or run package code. `--approve-plan HASH`
approves exactly the previewed task; changed inputs refuse with `plan.stale`.
JSON and redirected invocations never prompt. Decline aborts the task before
consumer writes. There is no blanket yes/repair/yolo flag.
Directories, symlinks and unsafe or unowned skill targets remain protected; only
validated regular native-role replacements enter the reviewed backup path.

Results have `schema_version: 2`, `command`, `ok`, `dry_run`, `changed`,
`would_change`, `transaction`, `data`, `actions`, `warnings` and `error`.
`data.scopes` lists examined roots and their project/user scope. Planning results
include `plan_hash`, actions, outcomes and the task review. Setup publications
retain separate transaction records; failure never erases earlier committed
effects or claims readiness. Filesystem readiness does not establish host loading.

Human output groups ordinary link/lock changes by location. Reviews name setup
code and its interpreter, target roles and locations, and exact files to back up
or replace. Internal store destinations stay in JSON. Terminal output uses
restrained color; `NO_COLOR` or `TERM=dumb` disables it. Redirected output remains
plain text. JSON always emits one result document without progress messages.

Unknown commands show a short usage guide and a plain error, with relevant group
commands for an unknown subcommand. Invocation mistakes omit transaction fields
from human output and retain exit class 2. Explicit `--json` retains the structured
error, including its code and transaction state; operational failures still report
their effects and recovery information.

Long terminal tasks report phases as they begin and elapsed activity every ten
seconds while a phase is running. Progress pauses during the confirmation question
and resumes immediately after approval. It describes activity, not estimated
percentages or successful completion. On failure, setup results distinguish
published, incomplete and unstarted actions; pre-setup diagnostics are not presented
as a fresh readiness check. A failed rollback retains both failure causes along
with the journal for explicit recovery.

Existing v1/v2/v3 state and recovery journal readers remain. Their operation IDs
are private engine contracts, not public command aliases. Never rerun a package
script during recovery. Bare `recover` and `recover --inspect` are observational.
`repair` guides interrupted setup recovery; advanced `recover --complete` or
`recover --rollback` select a direction explicitly as permitted by the recorded
phase.

## Shared resources and updates

`tap` lists sources; `tap NAME URL` approves one; `untap NAME` removes an unused
source while retaining cached data for explicit cleanup. Advanced operations are
`tap fetch`, `tap show`, `tap inspect`, `tap transport`, `tap repair-cache`,
`tap migrate` and `tap publish`. These action names are reserved as tap operands.
Development links use `skill dev-link`.

`search` matches names and descriptions in fetched catalogs. `info` reports skill
metadata and the declared project/personal workflow; neither command runs scripts.

Bundle browsing reads validated `mask-source.json` definitions at the approved cached
ref. Definitions contain source-qualified skills and optional target, version and
condition suggestions. Bundle install/upgrade/uninstall are guarded project/personal tasks using
the same planner, setup review, exact locks and journal as install. The plan hash
includes the exact definition source commit and digest, including a definition source
that contributes no package. Repeat install retains the previous expansion; changed
definitions require explicit upgrade. `--replace` replaces the named local bundle
contribution, with only exclusive unchanged unheld removals; it preserves manual and
overlapping contributions. `data.before`, `after`, `bundle`, `locked`, `added`,
`removed`, `preserved` and `versions` make membership and package changes diffable. Bundle membership is flat. `bundle uninstall` removes
only the named frozen receipt and exclusive unchanged unheld bindings. It preserves
manual/overlapping/held/locally edited bindings, promotes last-origin survivors to
manual selection and retains exact package rows. No current definition is read or
fetched; source approval and artifact ownership validation remain in force. Absent
contributions are guarded no-ops without registration. The public apply spelling
was replaced before release; no obsolete alias appears in help or capabilities.

`update` fast-forwards the program when safe and refreshes all tap catalogs; ahead,
diverged or detached program checkouts are preserved and reported. Uncommitted
changes the fast-forward does not touch stay in place (`program.preserved`);
overlapping ones hold the program with `program.blocking_paths`, and
`update --stash` moves only those into a new stash that MASK never applies.
Only an explicit `update` can advance the local program. `install` and `upgrade`
refresh tap catalogs when no successful refresh is recorded within 24 hours.
`data.refresh` reports catalog effects even if the consumer task fails.
`--no-update` skips that preliminary refresh. Task-specific fetches remain allowed.
`--offline` forbids all network. Preview and approved-plan application never
refresh. No cleanup runs automatically after upgrades.

## Cleanup and concurrency

`cleanup --dry-run` inventories verified unused artifacts, unused owned caches,
disposable backups, approved-setup records whose package is neither locked nor stored,
and recognized retired generated files. Live and recorded
registered locks, personal locks and declared references protect content. An
unavailable registered root prevents unsafe reference assumptions. Pending recovery
prevents cleanup. Unknown, linked, modified or unverified content is preserved and
reported. Incomplete setup staging without an ownership journal remains unknown.

Cleanup is a reviewed deletion task. It rechecks references and exact candidate
bytes before deleting only inventoried entries. It never deletes the active
`.mask.lock.json`, personal lock, current native-role lock or persistent writer-lock
files. There is no age-only backup retention threshold.

A persistent lifecycle lock covers resolution, preparation and activation for all
public modifying commands, including startup integration. Cleanup takes the same
lock, so it cannot collect artifacts prepared by a task before its registration
commits. The transaction writer lock remains separate. Lock-file existence does
not imply a stale lock and is never grounds for deletion.

## Integrations and advanced controls

Adapters and launch use the shared pinned readiness engine; generated startup
commands invoke `integration run`. Events require the existing readiness authority,
never prompt and never approve package setup. Only `worktree-setup` can rerun setup
approved earlier, under a `--reuse-setup` grant. `status --check --workflow-profile
SKILL=PROFILE` inspects selected declared requirements without running setup.

Agent target setters reconcile immediately; there is no separate `--apply` step.
Other advanced controls remain under `config`, `skill`, `project`, `user`,
`integration`, `selection-policy`, `compatibility` and `self`. Use capabilities and
command help for their exact arguments. Publication remains an explicit authoring
operation and is never part of install, upgrade or repair.

## Taps, payloads and caches

Approved taps name repository identities, refs and package layouts; artifact locks
name exact commits and byte digests. HTTPS and SSH spellings of supported forge
repositories share one identity. Transport preferences remain machine-local.
`tap fetch --locked` prepares the exact selected objects without upgrading them.
Ordinary consumers link to verified immutable store payloads; authoring checkouts
are used only by explicit development and publication commands. Unknown or corrupt
cache content is preserved for diagnosis. Every artifact check verifies the locked
source bytes and executable modes while preserving incidental `__pycache__` output.
Only flat, unlinked regular `.pyc`/`.pyo` files (and their numeric atomic-write
suffixes) inside payload directories are incidental. Entry, depth and byte bounds
still apply. Cache-only churn changes neither package identity nor preview consent;
linked, hardlinked, special, nested or mixed unknown cache contents and changed
source refuse status, readiness, recovery and cleanup verification alike. Git-shipped
bytecode remains invalid package content. Checks never delete caches to repair them.


## Cached selection locks

`lock` creates a v2 declaration's missing lock from fetched content and cannot
change an active consumer's versions. Existing resolutions stay fixed unless an
explicit eligible refresh is requested. `upgrade` owns active version transitions;
`repair` and `register` restore existing resolutions. Declaration and lock digests,
repository identities, selectors, package paths and content hashes are validated
together. Exact commit selectors stay fixed even without an explicit version hold.

## Selected updates and authoring exceptions

`upgrade TAP/SKILL` narrows version changes within the chosen scopes. It respects
explicit holds. Development links remain explicit live authoring exceptions:
`skill dev-link` chooses the authoring checkout and `--to-pinned` returns to the
locked payload. A binding records the checkout's durable directory identity. After
a restart renumbers an older binding, `--to-pinned` or the same `--authoring-root`
reviews its rebind; see the [recovery guide](../guides/recovery.md#development-links).
Scoped upgrade refuses active development links; `upgrade --all`
reports and skips them. `tap publish` requires named package paths, with separate
`--commit` and `--push` authorization. Recover pending journals with their owning
program before switching executables; neither update nor recovery resets a checkout.

## Exit classes

0 success; 2 invalid invocation; 3 invalid/missing configuration; 4 blocked task,
stale plan or missing consent; 5 external/filesystem/setup failure; 6 busy lock;
7 failed observational check; 8 pending/conflicting recovery; 9 incomplete fleet rollout, maintenance or catalog operation; 10 internal invariant;
130 interruption. Typed error codes refine these classes.

The [accepted amendment](../rfcs/plans/upgrade-readiness/accepted-surface.md)
records the owner decisions. Earlier engine/recovery detail is retained in the
[historical v1 contract](../rfcs/plans/upgrade-readiness/legacy-cli-contract-v1.md).

Bundle upgrade combines the latest fetched definition with newer unheld member
versions using the ordinary resolver, exact selector/immutable-ref rules and setup
review. Default scoped upgrade and upgrade --all include installed bundle receipts
in their existing per-consumer plan; upgrade ID remains package-only. `bundle_updates`
reports root, definition identities, additions/removals, preserved origins and package
revisions/digests. Source/constraint failures are blocked per consumer; unaffected
consumers may apply with the existing upgrade.incomplete partial-report exit.

## Inventory and exact update reports

- `mask inventory [--project PATH | --user | --all] [--include-unmanaged]`
  observes registered declarations, exact locks and current owned links.
  `mask skill where-used TAP/ID [--agent AGENT] [--scope user|project]` filters the
  same data. `--limit N` and `--offset N` page deployment rows. JSON includes
  local, bundle and frozen profile origins, observation basis and measured work.
- `mask update report [--project PATH | --user | --all] [--skill TAP/ID ...]`
  previews the ordinary upgrade from the current tap cache. With matching scope
  and selectors, its `plan_hash` can be used in `mask upgrade --approve-plan HASH`.
  `--allow-ref-rebind` and `--independent` have the same meaning as on upgrade.
  Fetch explicitly before reporting newer tap refs. The preview and guarded apply
  perform no automatic fetch. Cached ref movement and consumer-control changes
  stale the hash. Formatting, output destination and pagination do not.
- `mask diff TAP/ID --from COMMIT --to COMMIT [--patch]` compares exact cached
  or locally locked content using full lowercase Git commit IDs. Binary changes
  show size, hash and mode. Text patches are opt-in, bounded and sanitized for
  terminal display. The command reads Git objects or verified immutable artifacts.
- `mask update report --output FILE` saves a shareable JSON receipt.
  `mask report FILE --format text|json|html` renders it again without consulting
  the tap cache. An operation ID can identify a receipt stored at
  `MASK_HOME/reports/<hex digest>.json`. `mask report ... --output FILE`
  writes the chosen format to an absent destination. The shareable view replaces
  roots with numbered scope labels and omits endpoints and package contents.
  HTML uses escaped text and no active links or external assets.

Where-used `--fleet` reads an already recorded projection from
`MASK_HOME/fleet/inventory-observations.json`, or an explicit
`--fleet-observations FILE`. It never connects to devices. The projection
has `schema_version: 1`, a SHA-256 `desired_revision`, and `observations`.
Each observation has a device alias, UTC `observed_at`, its own
`desired_revision`, `scope`, nullable `agent`, qualified `skill`,
credential-free `repository`, nullable `payload_digest` and an `outcome`
of `installed`, `not_applicable`, `blocked` or `unknown`. An observation
for an earlier or different desired revision is `stale_receipt`. Missing
projection data is `unavailable`. These views establish no device cohort
coverage, receipt authenticity, live convergence or host loading.


## Fleet RPC

The [enrollment guide](../guides/fleet-enrollment.md) describes device/controller
signing identities, local grants and the SSH binding. The controller pins the
direct SSH endpoint and server ED25519 key and checks the signed device identity
and policy. `fleet device enroll --dry-run` performs a signed observational
probe before showing the plan hash. Fleet probes report each named device
separately. An incomplete probe exits 4 and retains the individual outcomes.
An enrollment with `--local` freezes the signed device and authority in the
active MASK home. The same-home exchange invokes the current MASK program's
stdio RPC through the current Python interpreter, with the usual framing,
time and output bounds. It accepts no caller-specified launcher or device path.

`mask rpc --stdio` runs one `mask.rpc.v1` request over a binary input/output
stream. The wire format is a four-byte unsigned big-endian length followed by
one UTF-8 JSON object. The frame limit is 8 MiB. Duplicate keys, trailing
bytes and unknown fields fail. stdout carries only the response frame. A
malformed frame or unavailable signing identity exits 4 with a bounded diagnostic.

A request has `intent` and detached OpenSSH `signature`. The closed intent
contains `schema_version` (1), `protocol` (`mask.rpc.v1`), `id` (the operation
ID), `device`, `controller`, `epoch`, `sequence`, `expires` (Unix seconds),
`revision` (SHA-256), `generation` (the expected local registry generation),
`action`, and `payload`. MASK signs compact sorted-key UTF-8 JSON with no
trailing newline. IDs and digests use their full canonical forms. New delivery
requires a live expiry of at most five minutes.
An auxiliary controller signs an additional `signer` field containing its
OpenSSH SHA-256 key fingerprint. The `controller` field continues to name the
exact locally enrolled primary identity. The device checks the marked key
against its locally reviewed auxiliary grant. An intent without a marker is
verified with the primary key. Revocation and scope checks precede effects.

| Action | Payload |
|---|---|
| `capabilities` | Empty object |
| `inspect` | Authorized `scope` alias and optional `rollout: true` for a granted rollout scope |
| `prepare` | `scope`, optional `acquire` (`exact` or `cached`), optional `artifacts`, optional exact desired `profile` |
| `apply` | `scope`, exact local `plan` digest from preparation, and the same `profile` if preparing a rollout |
| `receipt` | Target `operation` ID and signed intent `digest` |
| `cancel-request` | Target accepted `operation` ID and signed intent `digest` |
| `program-inspect` | Canonical `origin` and exact Git `candidate` |
| `program-update` | Same `origin` and `candidate`, with the reviewed `observed` digest |
| `upgrade-inspect` | Granted `scope` alias; optional exact `candidate` controls plus original `observed` digest and optional matching `profile` inspect the complete task without consumer changes or script execution. |
| `upgrade-apply` | Granted `scope`, reviewed `observed` digest, exact `candidate` controls, nullable `commit` authority and reviewed `task` digest (required for setup/replacement). A co-owned contribution also binds the exact `profile` and its published `desired` sequence and revision. |
| `tap-inspect` | Null `change` for inventory, or `change` with `kind`, `name` and, for an addition, exact `repository`, `ref` and `packages` |
| `tap-apply` | Exact inspected `change` with the reviewed `observed` digest |

The `upgrade_setup: 1` capability advertises exact upgrade task inspection. Its
response includes task actions, full setup/input/interpreter fingerprints,
workflow observations and cache/store preparation disclosure. The device
recomputes the reviewed task before consumer effects, checks source grants for
each affected setup/role package (including profile layers), and uses ordinary
staged setup and replacement backups. Incomplete setup cannot yield an
`applied_verified` maintenance receipt. Repeating an accepted task with setup
still required refuses with `fleet.setup_outcome_unknown`; resolve ordinary
local recovery/repair and review a fresh task. Older no-task requests retain
ordinary upgrades but cannot authorize setup or repair replacement.

Preparation can retrieve an exact approved commit using the device's own Git
authentication. Forwarding uses a signed request with up to 32 selected
package manifests and at most 5 MiB of total decoded file bytes. Each package
names its coordinate, exact commit and payload digest. Each regular file
supplies a portable package-relative path, logical Git mode, length, SHA-256
and base64 bytes. The device checks its local lock and per-source forwarding
grant before materializing verified files into the ordinary store.

A response has `response` and `signature`. The signed response binds the
request ID and digest, device and controller IDs, protocol/schema, status,
data and a nullable refusal code. Valid signed replies can carry a refusal
while the transport exits successfully. Intents and replies use
`mask-intent@mask.invalid` and `mask-receipt@mask.invalid`, respectively.
A completed apply receipt records its exact revision, generation, plan and
observed deployed bindings with their commits and payload digests.

The device advances its epoch and sequence high-water mark before accepting a
new apply or cancellation. Preparation can use the intended next sequence.
An operation ID retains its signed intent digest. An identical completed
request returns the durable result. A different digest for that ID, a stale
sequence for new work, or a mismatched generation refuses. A transport
timeout leaves delivery unknown. A separate signed receipt query can publish
the verified already-complete result after a disconnect. An unfinished
filesystem journal requires ordinary local recovery. Receipts record
`host_load: not_verified` because agent discovery is a separate observation.

## Fleet rollouts

A rollout grant permits exactly one controller-owned contribution per registered
scope. The `profile` RPC field contains a portable declaration and exact lock
with their SHA-256 revision. A null profile withdraws that contribution.
Without the field, RPC reconciliation retains the existing selection. The
device verifies local source permissions, exact package data, scope generation
and the prepared plan before ordinary journaled activation. Device-side
settings, pins and other independent contributions retain their own authority.

The approved control repository has one linear signed intent ref,
`refs/heads/mask-fleet`. Each signed revision binds the channel, controller,
epoch, sequence, prior intent digest, operation, frozen devices and scopes,
portable desired profiles, authorization expiry and optional source publication.
Desired revisions use `mask-desired@mask.invalid`. Compare-and-swap publication
checks the expected parent. Existing OpenSSH signing and Git transports are
separate. Device pull validates the history and locally observed sequence floor.
Under shared signing trust, the signed `signer` field selects the locally
approved auxiliary key for its reviewed history range. Admission and revocation
pin exact intent digests in the linear history. Primary signatures remain
valid outside that range. Shared targets carry the exact device identity and
an `authority` digest rather than a controller-local transport binding.
Devices and controllers compare it to their authorized device policy. Earlier
targets retain their original binding check.

The result includes `data.operation_id`, `data.desired_revision`,
`data.device_results`, `data.complete` and `data.installed_everywhere`. A verified
device receipt is tied to the exact request, device identity, scope, package
bytes and observation time. Possible outcomes include `applied_verified`,
`not_applicable`, `queued_offline`, `preparing`, `blocked`,
`recovery_required`, `unknown`, `canceled` and `superseded`. Historical receipts
describe their recorded revision and observation. `host_load` remains
`not_verified`. `operation show` and `operation wait` can succeed as observations
while `complete` is false. Remote recovery appears in its device row and makes
an aggregate rollout incomplete.

The device-side runner uses an independently configured receipt repository.
Receipts are written under
`refs/heads/mask-receipts/DEVICE_ID/OPERATION_ID`. Controller reports verify the
recorded device signature against the frozen target. Removing a receipt can
make evidence unavailable, and cannot establish a different device outcome.
See the [rollout guide](../guides/fleet-rollouts.md).

## Fleet maintenance

Maintenance-capable devices advertise `maintenance: 1` in signed capabilities.
Program and skill plans have distinct `data.kind` values, a `data.plan_hash` and
frozen target observations. Approval records are local to the controller. A
retry with the same command, target flags and approved hash uses the recorded
plan and previously verified receipts for up to seven days.

Each maintenance apply receipt binds the device, grant epoch, controller,
action, exact request payload and controller plan hash. Project members verify
the canonical commit ID, single parent and control-only Git tree difference
before any propagation. The transferred raw Git objects are limited to 72 KiB.
Program update acquires an exact commit from the approved origin and records the
ordinary local recovery journal before fast-forward. Unreachable inspection
reports `offline`, failed verification or delivery can report `unknown`, and
incompatible or unauthorized scopes have their own reported reasons.

Fleet upgrade reports `data.plan.project_check` at review and
`data.project_check` at the latest inspection, including after receipt replay.
`peer_differences` separates revisions, declarations and locks. Target
`controls`, `bundle_drift` and signed `observation.deployment` describe choices,
catalog drift and local readiness. `fleet.packages_current` refers only to a
scope's own package candidates. Conflicting project controls leave an ordinary
apply incomplete. A successful maintenance receipt alone cannot verify publication.

`data.fleet.project_inventory: 1` in capabilities advertises the private
[version 1 inventory](../guides/fleet-rollouts.md#check-projects-against-published-controls).
It binds the full selection and prevents project writes. Only this mode can
report `project_check.converged: true`. Check `publications`, `coverage`,
`matched` and `expected`. An incomplete inventory apply exits 9. A successful
preview reports the observations even if convergence is false.

See [fleet maintenance commands](../guides/fleet-rollouts.md#upgrade-skills-or-update-the-mask-program).

## Fleet tap catalogs

Compatible peers advertise `tap_management: 1` in signed capabilities. The
separate grant bounds the repositories and aliases eligible for dynamic source
authority. The enrollment descriptor remains stable as the catalog changes.
Existing static sources take precedence. Delegated sources carry
`forward: false` and use the device’s ordinary exact acquisition.

The approval hash binds the operation, frozen device observations and the
controller catalog effect. The device atomically replaces its catalog with
the new binding and committed result. A signed receipt binds the plan and
request and describes the before and after bindings. A stale observation
refuses a new mutation. Reapplying an approved plan within seven days can
recover previously committed receipts, including after a lost response.
Current catalog inspection is a separate signed read.

See [central tap commands](../guides/fleet-rollouts.md#manage-taps-centrally).
