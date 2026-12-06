# MASK-0152 engineering checkpoint

Assignment `/root/fleet_rebind` on `main`, mandate revision
`owner-2026-11-24-fleet-repair`. The [milestone plan](milestone-plan.json)
covers MASK-0152 AC1–AC5. Baseline `019efa67a3df0e26bf174944f49248468a1e4e6e`,
claim `d291842c7d3f577243405752c58d08f957bbb7f6` and tested implementation
`798415c3604fd6eeb51c9e93d0cd92ecbf6608b3`.

## Result and evidence

- AC1. Both archived baseline CLI programs ran on an enrolled fixture. A
  simulated device renumbering first produced `user.identity_changed` in
  fleet upgrade preview. An approved `register --user --rebind` committed
  `state.json`; repeating the fleet preview produced `fleet.scope_changed`.
- AC2. The new CLI restores the already-rebound personal scope and the fresh
  project scope in signed fleet upgrade preview. The device descriptor and
  controller binding are identical to the original values, including the
  authority epoch. The personal replay writes only `fleet/authority.json`.
- AC3. A same-path replacement registered locally still refuses
  `fleet.scope_changed` in both rebind and fleet upgrade. A revoked policy
  is preserved.
- AC4. The preview reports `fleet/authority.json` and each affected alias's
  before and after identities. Editing the snapshot after preview refuses
  `plan.stale`. Injected process exits exercised exact completion and
  rollback of both files. Drift and altered journal authority refused
  recovery and preserved the pending intent. Legacy journals still recover.
- AC5. The [recovery guide](../../../guides/recovery.md#device-number-changes-after-restart),
  [state architecture](../../../architecture/state-and-recovery.md#device-number-changes-after-restart)
  and [CLI contract](../../../architecture/cli-contract.md#complete-tasks)
  document the procedure and its authority boundary.

`python3 -B scripts/run_tests.py -j 6 -k tests.test_fleet_ -k tests.test_directory_rebind --slowest 5`
passed on macOS arm64. It ran 57 tests in 11 classes with zero skipped or failed.
Tests used disposable homes, local Git repositories and signed subprocess
fixture transport. The actual baseline reproduction also used isolated homes
and archived controller and device programs. `git diff --check` and
`python3 -B scripts/verify_documentation.py --root . --agent-skills ../AgentSkills`
passed. BetterLeaks reported zero findings on the implementation commit.

Changed code is in `mask_identity.py`, `mask_fleet.py`, `mask_cli.py` and
`mask_present.py`. The rebind journal schema and its public fleet and ordinary
recovery fixtures were updated. Self-review checked same canonical root and
scope matching, inode continuity, exact approval and recovery state, and the
absence of a public grant change. The card requires no attended or independent
acceptance. Native remote and live fleet effects remain with the coordinator.

## Ownership and next action

The engineering leaf's subprocesses are finished and fixtures are cleaned up.
There is no active writer, review server or protected review candidate. The
leaf made local commits only and left publication and device operations to the
coordinator.

On each affected device, run a fresh `mask register --user --rebind --dry-run --json`
or `mask register --project PATH --rebind --dry-run --json` for the selected scope.
Review `data.files` and `data.fleet_scopes`, then rerun the same scope and
`--rebind --approve-plan HASH --json`. Apply one preview at a time because the
authority snapshot is shared. Preview fleet upgrade again on the controller
under the same enrollment.
