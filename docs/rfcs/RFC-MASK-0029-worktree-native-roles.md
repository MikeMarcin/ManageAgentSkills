---
id: "RFC-MASK-0029"
title: "Prepare native skill roles before a worktree session starts"
status: "Implementing"
metadata: {"milestone_plan":{"id":"worktree-native-roles","path":"docs/rfcs/plans/worktree-native-roles/milestone-plan.json"}}
---

# Prepare native skill roles before a worktree session starts

A coordinator should be able to use its named role in the first session on a prepared worktree. Give MASK a way to restore exact, previously reviewed native role files during worktree setup. Give the calling skill enough information to check that the current host can actually launch the role.

## What failed

In the supplied worktree handoff, the first Codex thread encountered an unregistered detached checkout. Its ordinary Git bootstrap had left neither its log nor the project’s virtual-environment link. The checkout had no selected Codex Local Environment. Registration generated `.codex/agents/rfc-implementer.toml`, and repair after an RFC import brought its input lock up to date. `mask status --check` passed. The already-open thread’s spawn tool still had no field for choosing a native role. Work stopped before the card claim and benchmark. The generated TOML requests `gpt-6.2-sol` at `xhigh`. A fresh thread on that checkout has yet to be tested.

Codex’s managed-worktree Git command sets `core.hooksPath` to a disabled path, bypassing a file-based `post-checkout` hook. Its Local Environment setup runs when a worktree chat starts. Codex discovers custom role names when it loads a thread’s configuration, and reconnecting can resume the same loaded thread. Whether setup finishes before role discovery on the affected desktop build is still open. [Worktree Git implementation](https://github.com/openai/codex/blob/main/codex-rs/worktree/src/git.rs) · [Local Environments](https://learn.chatgpt.com/docs/environments/local-environment) · [Codex maintainer’s explanation](https://github.com/openai/codex/issues/58063)

MASK already emits a `worktree_setup_command` for Codex, currently an `integration run --event startup` invocation. Startup can restore approved deployment. Generating missing role files requires a reviewed installation task. The affected project ignores both the role files and their portable lock. Codex’s `.worktreeinclude` can copy ignored regular files and skips source symlinks. MASK must still register the destination and validate the files against its selected packages and inputs. [Existing integration](../../mask_integration.py#L256) · [MASK readiness and review](../guides/readiness-and-integrations.md) · [Codex worktree file copying](https://learn.chatgpt.com/docs/environments/git-worktrees#copy-ignored-local-files-into-managed-worktrees)

## Prepare the new checkout

Expose a synchronous, noninteractive worktree event through the public CLI. A selected Codex Local Environment calls it in the **new checkout**, after any project-owned prerequisites. Ordinary Git integrations can use the same preparation logic. Expose the invocation through `integration inspect` and `integration enable` so a project can compose it with its existing setup script. Report a configured command and observed host execution separately. [Existing workspace integration contract](RFC-MASK-0006-automatic-workspace-readiness.md#agent-startup-and-discovery)

```sh
mask integration run --event worktree-setup --offline --json
```

Resolve the physical project in that worktree, check its automatic-readiness authority, and register or reconcile its exact locked deployment for all effective targets. Return success only after the filesystem check. On failure, return nonzero with the root, blocker, any applied effects and the next action. For setup or replacement, show the exact `register` or `repair` preview for the checkout’s actual registration state, followed by the corresponding `--approve-plan` command. A missing cached package, missing input or revoked grant needs its own remedy. The event runs offline. Only the explicit reviewed task may run package code. [Registration and repair](../../mask_lifecycle.py) · [Event authority](../../mask_ensure.py#L92) · [Setup consent](../../mask_setup.py#L162)

### Reuse reviewed generated files

Static assets and coherent repository-owned roles already have a script-free path. For projects that ignore generated roles, extend the existing linked-worktree approval with an optional, repeatable skill selection. For example, preview the following in a prepared source checkout, then apply the reviewed plan with its returned hash.

```sh
mask integration approve --project . --linked-worktrees --reuse-roles implement-rfc --dry-run --json
```

The operator designates these exact definitions as suitable for sibling worktrees, much as a project can check definitions into Git. The preview shows the repository boundary, skill, lock identity, inputs, role names, configured routes, paths and hashes. Apply rechecks these facts and retains the verified regular role bytes locally. Eligible files must match both MASK’s ownership record and the portable lock, including the complete input values or recorded absences at the source. A role that embeds a checkout-specific path belongs on the destination-local setup path.

Existing descriptors and pins can use this option. Older approvals start with zero reusable sets. Selecting another skill adds its reviewed set. Replacing a set requires review of its new bytes and inputs. Approval covers materializing those files within the named boundary.

At restore, verify the physical Git common directory, project-relative location, destination authority and approved set. Match the locked package coordinate and payload, descriptor, setup action and parameters, effective targets, and every declared input digest or absence. Recheck after a branch switch or import. An unrelated commit can still match. Validate stored bytes and destinations, then publish roles and their lock through MASK’s journal. A miss returns to ordinary setup review. An edited file or conflicting producer follows the existing collision and replacement rules. Inspection lists reusable sets, revocation ends their automatic use, and cleanup can reclaim unreferenced bytes. The destination’s own plan installs its skill links and Antigravity discovery manifest. [Typed roles and input locks](../../mask_workflow.py#L448) · [Staged outputs and lock contents](../../mask_setup.py#L267)

## Use the role in the current session

Advertise preparation in `mask capabilities --json`. Read the selected host’s role names, paths and configured routes from `mask status --project PATH --check --workflow-profile SKILL=PROFILE --json`, or use `--user` for personal scope. The pinned `coordinator-implementer` profile requires `rfc-implementer` on that host. A disabled required target is unmet. An explicitly empty role profile needs only its existing core checks. Older MASK versions can use their existing preparation and preflight paths. [Requirement profiles](RFC-MASK-0023-selected-workflow-requirements.md) · [Pinned implement-rfc descriptor](https://github.com/MikeMarcin/AgentSkills/blob/68e77b8ffc6440236f745334c73ff25eedf02c13/skills/implement-rfc/mask-workflow.json)

| Observation | Action for the calling skill |
|---|---|
| Missing registration, stale inputs or incomplete role deployment | Surface MASK’s remedy for the physical checkout. Recheck after preparation. |
| Files ready, host capability unknown | MASK reports `host_load: not_verified`. Inspect the actual session’s native launch interface. Where the host accepts role names without listing them, an authorized named call can establish availability. |
| Selector absent, required role unavailable, or native spawn rejected | Hold the role-dependent work. In Codex, open a **new thread on the same registered checkout and branch**. If it still fails, report the effective project root, trust, client surface/build, exported selector and host error. |
| Name selectable | Treat this as discovery. Dispatch by exact native name. A successful host launch identifies the child. Record its startup acknowledgement and any host-exposed effective route separately from the configured route. |

AgentSkills owns the in-session check before `implement-rfc` releases role-dependent work. Other skills can use the same contract. Use the intended child’s normal startup acknowledgement. Its banner records what the child reports. Claims about the served model or enforced permissions require host evidence. A generic spawn with a model override or copied prompt lacks the named launch. Keep the selected strategy and apply its route policy. Bind observations to the session, checkout and definition. If preparation replaced a loaded definition, use a fresh session unless the host can establish that it loaded the replacement. [Current preflight](https://github.com/MikeMarcin/AgentSkills/blob/68e77b8ffc6440236f745334c73ff25eedf02c13/skills/implement-rfc/scripts/workflow_preflight.py) · [Native implementer contract](https://github.com/MikeMarcin/AgentSkills/blob/68e77b8ffc6440236f745334c73ff25eedf02c13/skills/implement-rfc/references/strategies/coordinator-implementer.md)

| Host | Discovery and startup contract |
|---|---|
| Codex | Project roles are `.codex/agents/*.toml`. Inspect the current thread’s native selector, such as `agent_type` on `collaboration.spawn_agent`. Where desktop setup runs too late, prepare the checkout first and open it as an existing local project. CLI users can use the existing strict `mask launch --agent codex` path. |
| Claude Code | Use Claude’s `Agent` tool with the named role from project or personal `.claude/agents/*.md`. Its warning-only `SessionStart` hook can request `reloadSkills`. |
| Antigravity App and CLI (`gemini`) | Use native `invoke_subagent` with the role’s configured model tier, including `inherit`. Roles live in `.agents/agents/*.md` or `~/.gemini/config/agents/*.md`. Preserve checkout-contained project discovery through `.agents/skills.json`, personal discovery through `~/.gemini/config/skills.json`, warning-only `SessionStart` context and `agy` for CLI launch. |

The host adapter owns its paths and hook protocol. MASK owns preparation and recovery. The active host supplies dispatch evidence. [MASK adapters](../../mask_adapters.py#L88) · [Claude custom agents](https://code.claude.com/docs/en/sub-agents) · [Antigravity custom agents](https://antigravity.google/docs/subagents/#invoking-subagents) · [Antigravity adapter closeout](../issues/60-done/MASK-0158-antigravity-corrections.md)

## Acceptance

- **RFC-MASK-0029-AC01** — Through the public CLI, prepare two disposable linked worktrees with repository hooks disabled. Exercise the pinned `implement-rfc` package and a second package with another role name. Compare restored bytes and configured routes with independently prepared destination outputs. A matching reviewed set needs zero generator executions in the new worktree. A repeat is a no-op.
- **RFC-MASK-0029-AC02** — A different repository, changed input or withdrawn authority cannot reuse a reviewed set. A stale approval, edited destination or interrupted publication follows the documented review or recovery path. Verify exit status, JSON, setup invocation count and actual files. A role-free skill and an explicitly empty role profile keep their existing readiness behavior.
- **RFC-MASK-0029-AC03** — Contrast a loaded Codex thread lacking the selector with a fresh desktop thread on the **same prepared checkout and branch**. The first stops before claiming work. The fresh thread must complete a no-edit `rfc-implementer` probe by native name. Establish which definition ran through host provenance or a project-only fixture marker absent from the probe prompt. Capture the build, thread, child identity, banner and any host-reported effective route. The incident’s configured route is `gpt-6.2-sol` at `xhigh`. Use a disposable equivalent for repository qualification and identify which checkout was actually tested.
- **RFC-MASK-0029-AC04** — Then create a disposable **desktop-managed** worktree with the Local Environment selected. Verify its project-owned setup step, completed MASK registration and filesystem check, and a successful native probe in its **first** thread. Record the observed order. If desktop loads roles too early, qualify the prepared-checkout recovery separately and leave first-thread support open for that build.
- **RFC-MASK-0029-AC05** — Exercise Claude and Antigravity through their own project and personal role paths, hook responses and launch entry points. A Codex selector failure must not block either host’s valid named dispatch. Use the actual AgentSkills preflight with the candidate MASK CLI, record the companion revision, and distinguish fixture results from live host observations. Runtime claims require evidence from the named host.

## Execution record

The implementation and acceptance record is [MASK-0159](../issues/50-blocked/MASK-0159-worktree-native-roles.md).
