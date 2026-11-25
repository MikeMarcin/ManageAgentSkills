# MASK-0154 engineering closeout

Assignment `/root/durable_identity` on `main`, run `mask-durable-identity`,
segment `implementer-01`. The mandate is the selected RFC draft at Git blob
`bbc927d55ecf879c51f9e2deecb21fad83d89383`. It was adopted unchanged in substance
as [RFC-MASK-0027](../../RFC-MASK-0027-durable-macos-directory-identity.md).
The [milestone plan](milestone-plan.json) binds MASK-0154 and AC01–AC06.

Baseline `a06952a3f114cbeb1b368f732ba57086d2e6a70d`, import `410c90c`,
claim `779c2942abb19c91155fda2323154d4c9e2c8100`, initial implementation
`df251ba97524a168f53c7a427f9dfcd7caec0fd9`, exact verified source candidate
`424cf04805c5d81ec5810c1c18bbc5f627e994a9`. The final candidate also binds newly created compatibility
overrides and fleet grants to the live volume when their registration is legacy.

## Criterion evidence

| Criterion | Direct observation | Result | Implementation |
| --- | --- | --- | --- |
| AC01 | Both native scopes stayed ready across an APFS device-number change. The separate Git common directory renumbered independently. Existing integration ownership and overrides applied, and inspection and registration preserved exact control and lock bytes. | Pass | `424cf04` |
| AC02 | An approved signed fleet upgrade applied both scope locks and deployed bytes. The signed public device descriptor, epoch 2 and controller enrollment matched their pre-remount values. | Pass | `424cf04` |
| AC03 | Moved canonical directory, replacement inode and different UUID with reused device and inode refused ordinary and signed operations. Both new registrations on the replacement volume remained blocked by the old fleet grants. | Pass | `424cf04` |
| AC04 | Both scopes accepted precise legacy bindings. Simulated absent and zero UUIDs required reviewed durable fallback, which retained the UUID and rejected a later renumbering without readable volume evidence. A known replacement UUID still blocked the original grants. | Pass | `424cf04` |
| AC05 | An archived CLI created both legacy registrations and four aliases. Its v1 journal completed, exposing the stale personal grant. Current migration rejected a stale approval and restored exact bytes after interrupted completion and rollback. Subsequent native renumbering preserved signed upgrade. | Pass | `424cf04` |
| AC06 | The native macOS 26.6.2 arm64 APFS procedure passed with exact inode, device and UUID results. Recovery guidance and acceptance distinguish simulated unavailability and process exits from actual remounts and replacements. | Pass | `424cf04` |

The [native acceptance report](../../../development/readiness-acceptance.md#durable-macos-directory-identity)
contains the device and inode numbers, UUID values, OS build, command
outcomes and simulation boundary. The
[recovery guide](../../../guides/recovery.md#device-number-changes-after-restart)
covers operator preview, approval, fallback and recovery.

## Verification

- `python3 -B -m unittest tests.test_durable_directory_identity -v` passed
  four tests on macOS 26.6.2 (25G83), arm64. Both APFS scenarios ran
  native directory probes and real signed CLI subprocesses. The fixture
  substituted transport delivery, missing and zero UUID observations and
  journal interruption points.
- `python3 -B scripts/run_tests.py -j 6 -k tests.test_fleet_ -k tests.test_directory_rebind -k tests.test_compatibility -k tests.test_git_integration -k tests.test_host_integration -k tests.test_readiness_entrypoints -k tests.test_pinned_recovery -k tests.test_inventory -k tests.test_launcher --slowest 5`
  completed with 136 passes, one Windows-only launcher skip and zero failures.
- A disposable pre-upgrade program clone ran `mask update --dry-run --json`,
  `mask update --json` without approval, a wrong approval, and the exact
  approved update against local Git remotes. It reached `424cf04`
  and read legacy state unchanged. The six-schema review retained protocol 2.
- `python3 -B scripts/verify_documentation.py --root . --agent-skills ../AgentSkills`
  and `git diff --check` passed after integration.

An early fixture invocation omitted `--no-update` and fetched the source
checkout's configured GitHub upstream at `MikeMarcin/ManageAgentSkills`.
The fetched revision remained `019efa67` and source HEAD remained `9aa28c0`.
The exact qualification used local bare Git remotes and explicitly disabled
program refresh for the fixture upgrade. The first fixture attempts also
revealed missing project commit authority, a missing initial tap fetch and
incompatible replacement metadata. The exact run corrected those fixture
conditions and exercised all cases.

## Scope and ownership

Changed surfaces are the CLI registry, workspace and pending validation,
readiness and integration ownership, compatibility overrides, and independent
fleet grants. Persisted state and selection schemas reference the reusable
directory identity model. Rebind v2 adds observed identity to reviewed intent
and retains the v1 reader. The existing generic stat identity remains available
to tap-cache and dev-link provenance.

The engineering leaf committed only explicit task paths. Fixture images,
homes, archives and local Git remotes were removed after verification.
The repository has its original worktree, and all task-owned commands have
finished. No review server or protected candidate remains. The RFC requires
no human or independent acceptance. Closeout review runtime was the
implementer's self-review. Publication and deployment are outside this mandate.

## Reopened MASK-0154

Assignment `/root/reopen_0154` on `main`, run `mask-durable-identity`,
segment `implementer-reopen-0154`. The owner's amendment reopens the card at
`975c83ea66acd45d41476d962a4431ce0e76ce04` to fix two verified defects.
Reopen commit `43e0f52`. Corrected source candidate
`eb59169b86a09fe9ba19c6f9be6d36a3cb8d8192`.

- **AC03–AC05.** The archived baseline CLI left a half-written fallback
  journal pending and returned `recovery.conflict` with exit 8 from inspect,
  complete and rollback on the return of the original UUID. The candidate
  replays the reviewed bytes after that UUID returns, preserves the pending
  journal when the device number changes or a conflicting UUID appears, and
  refuses a newly readable UUID with no prior evidence. The archived v2
  journal replayed its original edit set. The native archived v1 test also
  recovered its original registration-only edit set.
- **AC01 and AC05.** A baseline project rebind omitted the containing
  repository boundary from its observations and left inherited authority
  unavailable with the UUID missing. The candidate lists the repository and
  boundary identity, rejects a stale origin approval, and restores the
  matching boundary in the same recovery transaction. The CLI verified the
  approved checkout and a matching sibling, while unrelated repository
  approvals kept their exact values. A conflicting UUID on the parent
  boundary alone blocked recovery without writes.

### Reopen verification

- `python3 -B -m unittest tests.test_durable_directory_identity -v` passed
  four tests on the exact corrected candidate on macOS 26.6.2 (25G83),
  arm64 APFS.
  The [acceptance report](../../../development/readiness-acceptance.md#reopened-mask-0154)
  records the rerun's native observations, signed outcomes and simulated
  evidence changes.
- `python3 -B scripts/run_tests.py -j 6 -k tests.test_directory_rebind -k tests.test_fleet_maintenance -k tests.test_git_integration -k tests.test_readiness_entrypoints -k tests.test_pinned_recovery --slowest 5`
  passed 52 tests with zero skips or failures.
- A disposable bare program remote advanced a baseline clone to the exact
  candidate. `mask update --json` required consent, a wrong hash was stale,
  the cached `--dry-run` preview matched, and the approved update left
  registration bytes identical. Protocol remained 2. The schema reviewer
  listed the new v3 schema as additive and classified the changed pending
  union as breaking. Runtime tests verified recovery for v1 and v2.
- `python3 -B scripts/verify_documentation.py --root . --agent-skills ../AgentSkills`
  and `git diff --check` passed.

The candidate changes `mask_identity.py`, `mask_ensure.py`, `mask_present.py`,
the pending schema union and the v3 rebind schema, the directory identity
tests, the recovery and state guides, and the live RFC. Closeout updates this
checkpoint, the acceptance report, and the card and RFC tracker. The source
checkout is the only worktree. Local test roots, archives, bare repositories
and APFS images are disposable. No publication, deployment, or real upstream
fetch was performed during the reopen. No human, independent or other native
obligation remains within this correction. Closeout review runtime was the
implementer's self-review. The next action is coordinator handback.

## Recovery after an origin change

Assignment `/root/rollback_0154` on `main`, run `mask-durable-identity`,
segment `implementer-origin-rollback`. The owner's follow-up at
`bbee6fd692c3b8e3f0a6bfd22c0181e1b9f7f98a` is limited to interrupted rebind
recovery with no reviewed repository approval edits. Reopen commit
`57f6bcc6b4f5189f22f800cc684e78bbd86aceca`. Verified source candidate
`b7a611ead5a6d1ef6f9602d3fb38d2fd7da8ec2a`.

- **AC05.** The archived baseline reproduced `recovery.conflict` after
  adding a matching origin to a checkout with a pending registration-only
  rebind. The candidate allowed read-only inspection, exact-byte rollback
  and exact-byte completion. Recovery cleared the journal and preserved
  the Git origin, unrelated approval bytes, declaration, lock and skill
  link. A journal that identifies an unchanged repository boundary still
  checks directory evidence. All three modes still refuse origin drift
  when the journal changes a repository approval.
- **AC06.** Four tests passed on native macOS 26.6.2 (25G83), arm64 APFS.
  The report records device, inode and UUID observations, signed upgrade
  outcomes and the simulated evidence and interruptions.
  [Native and fixture results](../../../development/readiness-acceptance.md#mask-0154-recovery-after-an-origin-change)

The fix applies the live origin check only to v3 journals with a derived
repository approval edit. Inspection, completion and rollback share that
validation. Prepare-time approval hashes and the check under the writer
lock still bind the selected repository. Recovery verifies any recorded
repository against the journal's containing approvals and checks the
reviewed directory evidence and exact control snapshots. Version 1 and 2
journals retain their original derivation.

- `python3 -B -m unittest tests.test_durable_directory_identity -v` passed
  four tests.
- `python3 -B scripts/run_tests.py -j 6 -k tests.test_directory_rebind -k tests.test_fleet_maintenance -k tests.test_git_integration -k tests.test_readiness_entrypoints -k tests.test_pinned_recovery --slowest 5`
  passed 54 tests with zero skips or failures. Both verification commands
  allowed file transport and fixture-substituted SSH.
- `python3 -B scripts/verify_documentation.py --root . --agent-skills ../AgentSkills`
  and `git diff --check` verified the closeout.

The source commit contains `mask_identity.py`, `tests/test_directory_rebind.py`
and `docs/architecture/state-and-recovery.md`. Closeout updates this
checkpoint, the readiness report, the card and the RFC tracker. Verification
used disposable fixture homes, APFS images and local Git remotes. The
source checkout was the sole worktree and all task-owned commands finished.
Closeout review runtime was the implementer's self-review. Required
acceptance is complete and the next action is coordinator handback.
