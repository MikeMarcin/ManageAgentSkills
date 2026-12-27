---
id: "RFC-MASK-0030"
title: "Reuse approved setup in linked worktrees"
status: "Accepted"
---

# Reuse approved setup in linked worktrees

Let a new worktree generate its own native roles when the user has already
approved and run that exact package's setup on this device. Setup for a package
version the user has never approved still stops for review.

## What failed

On 2026-12-26 T3 Code created an AgentSkills worktree from `origin/main`. The
main checkout was 12 commits behind. The worktree's lock selected a newer
`implement-rfc` payload and its `project.json` and `project.md` differed, so the
reviewed role set approved from the main checkout did not match
([RFC-MASK-0029](RFC-MASK-0029-worktree-native-roles.md)).
`integration run --event worktree-setup` exited 4 with `workflow.incomplete`.

The user's personal scope had moved to that same payload 31 minutes earlier, and
its approved setup had generated roles 13 minutes before the failure. MASK keeps
no record that this setup was approved, so it asked again for the same code. Every
worktree would have failed the same way until the main checkout was updated,
repaired and approved again.

## Behavior

### Record approved setup

When a setup action that the user explicitly approved finishes and publishes its
roles, record its identity on this device. The identity covers the package
coordinate, the digest of the complete package bytes, and the action's ID,
entrypoint, parameters and timeout. Any scope and any task that can approve setup
creates the record. A personal approval counts for a project because both run the
same script from the same bytes.

The record excludes consumer inputs, root, target agents and interpreter version.
Keep the approving root for inspection. Failed, declined or partly preserved setup
creates no record, and neither does a reused run or the recovery of an interrupted
publication. Mutable development links are
ineligible. If the record cannot be saved, setup still succeeds with a warning.

### Opt in

```sh
mask integration approve --project . --linked-worktrees --reuse-setup implement-rfc --dry-run --json
mask integration approve --project . --linked-worktrees --reuse-setup implement-rfc --approve-plan HASH --json
```

`--reuse-setup` is repeatable, takes a skill ID or `TAP/ID`, and combines with
`--reuse-roles`. It needs `--linked-worktrees`. It grants the exact actions the
source checkout's locked package declares for its generated roles. An action added
by a later version needs a new grant.

The preview names each action, package fingerprint, script and repository boundary.
It states that approved versions will run in linked worktrees with that worktree's
own inputs, without another review, and that setup code is not sandboxed. Applying
the grant also approves the current package's action, so an existing installation
needs no backfill. Like role reuse, applying requires the reviewed plan hash. A
later approval with `--linked-worktrees` keeps the grant. Revoking the source's
approval, or approving it without `--linked-worktrees`, ends it.
`integration inspect` lists the grants and the recorded versions.

### Run in the worktree

The `worktree-setup` event restores a matching reviewed role set first. For a
skill whose roles are still missing, it runs setup when all of these hold:

- The checkout is a linked worktree of the approving source, within its verified
  physical Git boundary, and is authorized for automatic readiness.
- Every setup action the skill needs is granted and has a recorded identity that
  matches the locked package now selected.
- Required inputs are present. No role destination for the skill is edited,
  unmanaged or colliding.

It uses the existing staging, output validation, journal and recovery, with this
worktree's inputs. The result names the reused approval. A repeat is a no-op. The
event stays offline and never prompts.

Otherwise the event behaves as it does today: exit 4, the exact review command in
`next_action`, and a reason the approval could not be reused. Completing that
review records the version, so later worktrees need no further approval.

`--dry-run` and `--check` never run setup. A dry run reports that approved setup
would run. Startup, checkout, merge, rewrite and commit events keep their existing
rule and never run setup.

## Trust

The grant accepts one new exposure: approved code can run against a branch's
changed inputs without another review. It does not admit unreviewed package bytes.
Existing limits still apply to destinations, output count, size and time. The
grant is opt-in per project and local to the device. It is absent from project
files, so a branch cannot turn it on.

An older MASK version refuses `integration.json` once it contains this grant, as
it did when reusable role sets were added. Revoke the grant before downgrading.

## Out of scope

Approving future package versions in advance, running setup from other events,
sharing approvals between devices, and changing how T3 Code creates worktrees.

## Acceptance

All checks use the public CLI in disposable repositories and MASK homes.

- **RFC-MASK-0030-AC01** — Reproduce the failure: the source checkout is behind,
  the worktree locks a newer payload with changed inputs, and only the personal
  scope has approved that payload. Without the grant the event exits 4 and runs
  nothing. With it, the unchanged `worktree-setup` command exits 0, runs setup once
  and passes `status --check`. Its roles match an independently reviewed `repair`.
  A repeat changes nothing.
- **RFC-MASK-0030-AC02** — The event runs no setup and exits 4 for an unapproved
  payload, an ungranted action or skill, a revoked grant, another repository, a
  development link, a missing input, and an edited or unmanaged role. Dry run,
  check and every other event also run no setup. Failed, declined and reused setup
  create no record. Completing the offered review lets the next worktree succeed.
- **RFC-MASK-0030-AC03** — A matching reviewed role set still restores without
  running setup. Interrupting a reused setup leaves a journal that existing repair
  or recovery resolves without rerunning package code. A changed package, input,
  grant or record between planning and launch stops the run.
- **RFC-MASK-0030-AC04** — Preview, stale-hash refusal, inspection, human output,
  capabilities and cleanup cover the grant and its records. Guides and the CLI
  contract describe the new rule and its trust tradeoff, including T3 Code setup.

## Execution record

The implementation and acceptance record is
[MASK-0163](../issues/30-in-progress/MASK-0163-reuse-approved-setup.md).
