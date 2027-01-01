# Readiness, setup and integrations

A task succeeds when declared links, native roles and required consumer inputs are
ready on the filesystem. This does not prove that a running agent has loaded them.
Restart running agents after changing their files.

## Choose the task

```sh
mask register          # fresh clone or worktree: enroll and restore declared pins
mask install SKILL     # add a skill and complete setup
mask upgrade           # newer allowed versions and complete setup in this checkout
mask repair            # restore this checkout without moving pinned versions
mask status --check    # inspect only; nonzero when attention is required
```

Add `--user` for personal skills. Upgrade, repair and status accept `--all` for
every registered checkout plus personal skills. Pin/unpin hold or release selected
versions; upgrade still completes setup for held skills.

A passive `mask-workflow.json` package descriptor may declare required consumer
inputs, static native roles and setup actions that generate roles. Consumer inputs
are not invented. Missing or invalid required inputs block the task before consumer
mutation and name the files that need attention.

## One review before changes

MASK builds the complete task before changing declarations, locks, registration or
deployment. Required setup scripts and replacement of edited regular native role
files appear in one terminal review. Declining applies no consumer changes.

```sh
mask upgrade --dry-run --json
mask upgrade --approve-plan RETURNED_HASH --json
```

Preview never fetches, writes or runs package code. Prepare catalog content with
`mask update` or `mask tap fetch` if needed. An approved-plan application does not
refresh content; changed inputs invalidate the hash. JSON and redirected commands
never prompt. There is no blanket `--yes`, `--repair`, `--yolo` or separate setup grant.

The review identifies the package, content fingerprint, interpreter, script, roots
and generated roles. Replaced regular role files receive durable backups under
`MASK_HOME/backups`. Skill-directory collisions and unsafe paths remain protected.
Explicit `cleanup` can later remove verified disposable backups.

Setup runs in an owned staging directory with a versioned request and bounded
process/output limits. MASK validates requested native role files before journaled
publication. Setup code is not sandboxed; the approval is permission to execute the
named package action. A script failure leaves a nonzero result and reports earlier
committed effects honestly. Recovery never reruns a script.

Descriptors can supply a separate `scopes.user` contract. Personal setup is rooted
in the registered home and need not require project context. Native role destinations
are `.codex/agents/`, `.claude/agents/`, and `.agents/agents/` for project
Antigravity or `~/.gemini/config/agents/` for personal Antigravity. The generated lock lives under
`.mask/generated/SKILL/native-roles.lock.json`. The older skill-config lock is a
fallback while it remains in use; cleanup removes it only when a verified replacement
and complete current workflow make it disposable.

## Optional automatic readiness

Explicit register/install/repair/upgrade need no standing readiness grant. Automatic
Git and host events retain their separate, explicit physical-root authority:

```sh
mask integration approve --project /path/to/project --dry-run --json
mask integration approve --project /path/to/project --approve-plan RETURNED_HASH --json
mask integration enable --project /path/to/project --git
mask integration enable --project /path/to/project --agent codex
mask integration inspect --project /path/to/project
```

Approve only the roots or linked-worktree boundary you intend. Enabling an adapter
does not itself grant readiness or setup authority. Generated hooks invoke
`integration run --event EVENT`; events never prompt and never approve new package
setup. Only the `worktree-setup` event can rerun setup you already approved, and only
after you [allow it](#reuse-approved-setup). Events restore approved locked deployment and report unmet workflow requirements.
Run an explicit repair when setup needs review.

```sh
mask launch --agent codex
mask launch --agent gemini -- -p "Summarize this checkout"
mask integration disable --project /path/to/project --git
mask integration revoke --project /path/to/project
```

Launch uses the same readiness service before starting the selected host. Host
settings and hooks are ownership checked; unrelated settings are preserved.
`mask launch --agent gemini` starts Antigravity CLI (`agy`). Antigravity's generated
`SessionStart` hook reports blocked readiness as context and continues the session,
including in headless mode. [Antigravity CLI](https://antigravity.google/docs/getting-started?tab=cli) · [SessionStart hooks](https://antigravity.google/docs/hooks#sessionstart)

MASK accepts passive Antigravity roles with a single-line name and description, boolean
`mainAgent` and `subagent` flags, documented model tiers, and string lists of supported
tools and contained skill paths. Roles can disable command execution or use the
host sandbox. [Antigravity custom subagents](https://antigravity.google/docs/subagents#frontmatter-configuration-yaml)

`status --check --workflow-profile SKILL=PROFILE` supports observational requirement
profiles for workflow helpers. A selected profile cannot suppress core deployment
or source/tracker failures. Add `--workflow-agent codex|claude|gemini` to inspect
the profile on the active host. An explicitly required disabled target fails the
check. An empty profile still checks core readiness. Role rows report the expected
path, status, observed hash and configured route. The canonical AgentSkills preflight negotiates this
entrypoint from capabilities and retains compatibility with older MASK versions.

## Prepare linked worktrees before launching a host

Run the command reported by `mask integration inspect` or
`mask integration enable` from the new checkout. In a Codex Local Environment,
place it after the project’s own setup steps. It also works when Git hooks are
disabled.

```sh
mask integration run --event worktree-setup --offline --json
```

The event resolves the physical project, checks automatic-readiness approval,
uses the exact locked packages already available locally, and verifies the
resulting role files, discovery and links. A missing cache or input has its own
remedy. If generation or replacement needs approval, the result supplies the
exact `register` or `repair` preview and its approval command. Effects already
committed by the event appear in the result.

To reuse ignored generated roles, prepare the source checkout with reviewed setup.
Then preview and approve the named role sets for sibling worktrees of the same
physical Git repository. Repeat `--reuse-roles` to select multiple skills.

```sh
mask integration approve --project . --linked-worktrees --reuse-roles spec-toolkit-core --dry-run --json
mask integration approve --project . --linked-worktrees --reuse-roles spec-toolkit-core --approve-plan RETURNED_HASH --json
```

The preview discloses exact package and input identities, configured routes, role
paths and hashes. The source role bytes must match MASK ownership and the portable
lock. Approve from the Git worktree root. Identical locked packages, effective
targets, declared input bytes and recorded absences are required in the destination.
Use destination-local setup for generated definitions that contain its checkout path.
Edited or conflicting destinations stay subject to normal repair review. Revoke the
source’s grant to end reuse. Explicit `cleanup` can reclaim unreferenced reviewed bytes.

When a declared input changes, run `mask repair` in the **source checkout**.
For example, adding an RFC to a project's link inventory can change
`project.json` while leaving every role definition identical. If setup is
needed, the review for `repair`, `register` or `upgrade` includes a conditional
refresh for previously approved sets whose only difference is the inputs.
Review the new inputs and expected role hashes with `--dry-run --json`.
MASK updates the saved set only after successful setup reproduces the exact
expected files and lock. The previous input version then stops matching.
If the role files, package or targets change, review a fresh
`integration approve --linked-worktrees --reuse-roles` plan as shown above.

### Reuse approved setup

Restoring reviewed roles needs identical packages and inputs. A new worktree often
starts from a newer branch, where both can differ. You can also let linked worktrees
run the setup themselves, as long as you have already approved that exact package
version's setup somewhere on this device, for example in your personal scope:

```sh
mask integration approve --project . --linked-worktrees --reuse-setup spec-toolkit-core --dry-run --json
mask integration approve --project . --linked-worktrees --reuse-setup spec-toolkit-core --approve-plan RETURNED_HASH --json
```

Repeat `--reuse-setup` for more skills, and combine it with `--reuse-roles` if you
want both. The grant covers the setup actions the source checkout's locked package
declares. If a later version adds an action, review a new grant.

**What you accept:** approved setup code can run against a branch's changed inputs
without another review. Setup code is not sandboxed. Package bytes you have never
approved still stop for review. The grant is stored only on this device, so a branch
cannot turn it on.

MASK remembers each version whose setup you approve and that finishes completely.
Applying the grant also approves the source checkout's current version. The event
first restores a matching reviewed role set. Otherwise it runs approved setup, and
`data.reused_setup` names the approval it used. It runs nothing for a skill, exits 4
and offers the usual review when any of these apply. `data.setup_reuse_refusals`
gives the `reason`:

| Reason | Meaning |
|---|---|
| `not_approved` | This exact version's setup was never approved on this device. Complete the offered review once; later worktrees then succeed. |
| `not_granted`, `action_not_granted` | The source checkout has not allowed this skill, or one of its setup actions. |
| `not_linked_worktree` | The checkout is not a linked worktree of a Git repository. |
| `inputs_unavailable` | A declared input is missing or invalid. |
| `role_conflict` | A role file was edited, is not managed by MASK, or conflicts with another skill. It is preserved. |
| `setup_unavailable` | The package's setup cannot run in this checkout. |
| `record_invalid` | The saved approval is damaged. Reviewing the setup again replaces it. |

Mutable development links are never eligible: the event stops with `dev_link.active`.

`mask integration inspect --project .` lists the grants and remembered versions.
Another approval with `--linked-worktrees` keeps the grant. Approving without
`--linked-worktrees`, or `integration revoke`, ends it. Older MASK versions refuse
the approval file while it contains this grant. Revoke it before downgrading.

### Host loading

The configuration command and the filesystem check leave host loading
`not_verified`. Use the active session’s native role selector and launch by name.
If a Codex desktop build loads roles before setup finishes, prepare the checkout
first and open a new thread on it as an existing project.

### T3 Code worktrees

T3 Code runs a project script when it creates a worktree. Start in the
prepared main checkout. For a project with ignored `spec-toolkit-core` roles,
include the role set in the approval. Repeat `--reuse-roles` for other
generators. Omit it for projects without generated roles.

```sh
mask integration approve --project . --linked-worktrees --reuse-roles spec-toolkit-core --dry-run --json
mask integration approve --project . --linked-worktrees --reuse-roles spec-toolkit-core --approve-plan RETURNED_HASH --json
```

T3 Code can create a worktree from a branch newer than your main checkout. To keep
those worktrees working once you have approved the newer version's setup anywhere on
this device, add `--reuse-setup spec-toolkit-core` to both commands. Read
[what you accept](#reuse-approved-setup) first. The project script below stays the
same.

Then add a project script in T3 Code with **Run on worktree create** enabled:

```sh
mask integration run --event worktree-setup --offline --json
```

Scripts are T3 Code settings on each machine, not repository files. Each person
adds the script to their own project. If `mask` is not on the PATH that T3 Code
uses, give the absolute path to the Python interpreter and `mask.py`. Without
the approval, the script stops with `integration.approval_required` and changes
nothing.

If the setup terminal reports `workflow.incomplete`, check
`data.setup_reuse_refusals` for why approved setup could not run. For reviewed role
sets, check `data.role_reuse_mismatches` for the source checkout, differing fields and
changed input paths. If the source and new worktree should agree, repair the
source and check its approved set with `mask integration inspect --project . --json`.
If the source was already repaired with an older MASK, repeat the explicit
role-set approval above. Rerun the setup command in the new worktree.
For a deliberately different branch, use the destination's `data.next_action`
to review local setup instead.

Claude Code and Antigravity have no comparable step when they create a worktree.
Claude Code's `WorktreeCreate` hook replaces worktree creation instead of
following it. Run `mask register` in those worktrees, or start Claude Code with
`mask launch --agent claude`. Avoid Git hooks for this purpose. They run after
every checkout, commit, merge and rebase, whichever tool runs Git.
