---
schema: "implement-rfc.card.v1"
id: "MASK-0159"
title: "Prepare native skill roles before a worktree session starts"
status: "Blocked"
rfcs: ["RFC-MASK-0029"]
depends_on: []
closeout_for: ["RFC-MASK-0029"]
priority: "P1"
metadata: {"milestone_plan":{"id":"worktree-native-roles","path":"docs/rfcs/plans/worktree-native-roles/milestone-plan.json"}}
acceptance: [{"criterion":"RFC-MASK-0029-AC01","outcome":"pass","revision":"04445bdbc9de31132acb4a7bce1d67e3e9340e89","evidence":{"kind":"command","detail":"Public offline worktree runs restored exact pinned and alternate package outputs with hooks disabled. No-op repeat and zero automatic setup execution observed."}},{"criterion":"RFC-MASK-0029-AC02","outcome":"pass","revision":"04445bdbc9de31132acb4a7bce1d67e3e9340e89","evidence":{"kind":"command","detail":"Public worktree suite verified package and input boundaries, edited files, stale approval, recovery, and role profiles."}},{"criterion":"RFC-MASK-0029-AC03","outcome":"pending","revision":"04445bdbc9de31132acb4a7bce1d67e3e9340e89","evidence":{"kind":"observation","detail":"Prepared checkout passed the filesystem check. Hosted desktop controls were unavailable. The separate CLI run did not establish desktop discovery."}},{"criterion":"RFC-MASK-0029-AC04","outcome":"pending","revision":"04445bdbc9de31132acb4a7bce1d67e3e9340e89","evidence":{"kind":"observation","detail":"Desktop-managed first-thread setup timing remains unobserved."}},{"criterion":"RFC-MASK-0029-AC05","outcome":"pending","revision":"04445bdbc9de31132acb4a7bce1d67e3e9340e89","evidence":{"kind":"observation","detail":"Exact canonical project and personal preflight passed, both hook protocols were exercised, and the Claude project named marker probe passed. Personal Claude dispatch and Antigravity named dispatch remain pending."}}]
blocked_by: "native-host-observation"
---

# MASK-0159 Prepare native skill roles before a worktree session starts

RFC_BASE_SHA: 68cd80cb5be06a4099f6bd84f0705e42034604e5
Planned cards: MASK-0159

| Criterion | Check | Outcome | Implementation revision |
|---|---|---|---|
| RFC-MASK-0029-AC01 | Public worktree event on macOS with hooks disabled and two locked packages | Pass | `04445bd` |
| RFC-MASK-0029-AC02 | Public mismatch, replacement preview, profile and recovery tests | Pass | `04445bd` |
| RFC-MASK-0029-AC03 | Same-checkout fresh Codex desktop thread and native marker probe | Pending | `04445bd` |
| RFC-MASK-0029-AC04 | Desktop-managed worktree with selected Local Environment and first-thread probe | Pending | `04445bd` |
| RFC-MASK-0029-AC05 | Canonical preflight, hooks, and strict launch paths for Claude and Antigravity | Pending | `04445bd` |

The [live RFC](../../rfcs/RFC-MASK-0029-worktree-native-roles.md) owns the acceptance criteria. The [import record](../../rfcs/assets/worktree-native-roles.LIVE_IMPORT.md) records the original draft and mandate.

## Acceptance

Complete all five criteria in the live RFC on the bound candidate. Preserve
the desktop and other live-host checks as pending until the named runtime
observations exist.

## Execution record

Run `worktree-native-roles`, segment `native-implementer-1`, mandate
`original-draft-v1`. The assignment covers the supplied RFC draft through its
single adopted worktree role milestone. MASK candidate `04445bdbc9de31132acb4a7bce1d67e3e9340e89`.
Canonical AgentSkills preflight candidate `aba250db12f6e6fdca25e31489f8a8ec26494ab5`.
The selected recipe and its original fingerprint are in
[the strategy snapshot](../../rfcs/plans/worktree-native-roles/strategy-selection.json).

- AC01. Two linked worktrees matched 28 role files and two role locks byte-for-byte against a separately generated checkout. The alternate generator launch counter was unchanged and the second event had a fail-on-generator-execution guard. Both repeat events were no-ops. The locked implement-rfc package was 68e77b8ffc6440236f745334c73ff25eedf02c13. The compared project checkouts were
  `restored-composition`, `restored-unrelated-commit` and `generated-reference`
  under the disposable `mask-worktree-roles.tstQgh` fixture. The primary and
  reference checkout revision was `e49a5b5618fc62251a0f5a18f9eb70489710083f`.
  The unrelated commit was `57c49fab9167c010f9a3630b6c36e0e49cc03643`. The Codex role
  reported `gpt-6.2-sol` at `xhigh`. The unrelated empty commit had no effect on
  reuse. The Antigravity manifest resolved to the selected checkout-local payload.
  An exact `04445bd` replay fetched the same pin by explicit ref. With two
  alternate role targets, both automatic worktrees matched 31 files against
  independent generation. Both repeats were no-ops and the generator count
  was unchanged.
- AC02. Public subprocess tests rejected a different repository and revoked authority,
  preserved an edited destination, detected the optional input changing from absent
  to present, and produced the reviewed registration or repair plan for the observed state.
  A forged parameter digest made approval stale. Interrupted publication completed
  or rolled back through the journal with the generator launch count unchanged.
  Role-free deployment and empty profiles passed. A Codex-disabled profile failed on
  Codex while the corresponding Claude check passed.
- AC03. The session could not control the desktop app or create a new desktop thread on the prepared checkout. A separate Codex CLI 0.177.1 run observed an untrusted-local-configuration warning and no selectable named role in that thread.
  That observation was on the CLI and did not qualify desktop.
- AC04. Desktop worktree setup ordering and first-thread role discovery require a live desktop run. The observed local
  ChatGPT desktop version is 26.1204.51411, build 36969.
- AC05. Exact candidate preflight passed for the three project hosts and Claude and Antigravity personal scopes. Live Claude project native dispatch passed. Claude personal native dispatch and Antigravity native dispatch remain unobserved.
  Claude Code 2.1.345 launched via strict MASK on `restored-composition`, session
  `6b5a5e10-bfde-470d-afa2-22be8e835f95`, Agent call
  `toolu_01Th3BRXWBxY3F5jjH9Ho9W7`. The exact named child returned a project-only
  generated marker absent from the prompt. Its reported Opus 5.5/medium banner
  is acknowledgement evidence. Effective child effort remains unverified.
  The private Claude project JSONL SHA-256 is
  `7e9e486efd3e24e29625ed684251560efb858c5f9570178cfccbc176b8e6dd95`.
  The project and personal hook helpers returned Claude `reloadSkills: true`
  and Antigravity warning-only `injectSteps` with a system message. Isolated
  Claude personal discovery exported the role, and a login block stopped its
  actual invocation. Antigravity App 2.39.0 and CLI `agy` 1.5.28 were present.
  The project CLI run exported `invoke_subagent` and stopped at an individual
  quota HTTP 429 before a named call. Both routes remain pending for live cases
  that could not dispatch.

## Commands and ownership

- MASK selected 68 regression cases through `scripts/run_tests.py -j 6` with
  filters for worktree roles, Git and host integrations, workflow profiles and
  deployment, readiness entry points, launch, cleanup and public management.
  Sixty-six passed. One Windows launcher case skipped on macOS. The new disabled
  target test initially supplied the wrong arguments to the existing agent setter.
  The corrected public CLI test passed in an isolated rerun.
- AgentSkills `test_mask_workflow.py` passed 13 cases.
  `test_strategy_mask_public.py` passed through installed links in two disposable
  consumers with the candidate MASK program selected explicitly. The project
  preflight used `workflow_preflight.py --repo-root ROOT --strategy
  coordinator-implementer --agent HOST --mask MASK_PROGRAM --json` with the
  corresponding host per run. Personal preflight added `--mode personal`.
- The candidate diff lists every owned implementation path.
  Use `git show --stat 04445bd` in MASK and `git show --stat aba250d` in AgentSkills.
  The four private verification worktrees were removed and original repository
  worktrees were preserved. No writer, external command or review server remains
  assigned to this milestone.

## Resume native qualification

Recreate the fixture in a disposable Git repository and an isolated MASK home.
Install the exact implement-rfc pin above from a local bare tap after adding a
unique marker to the project rules used by the generated role. Track the MASK
declaration, exact lock and workflow inputs. Ignore the native generated roles,
discovery and portable role lock. Review the role-set approval and prepare a sibling
checkout with the documented [worktree event](../../guides/readiness-and-integrations.md#prepare-linked-worktrees-before-launching-a-host).
Use Codex desktop 26.1204.51411 build 36969 for matching qualification, or
record the different tested build. Open the same prepared checkout and branch
first in the thread lacking the native selector, then in a new thread. Hold
the first thread before claim. In the fresh thread, issue the no-edit exact
named `rfc-implementer` probe without the project-only marker in its prompt.
Record the trust state, selector, thread, child identity, returned marker or
host definition provenance, startup banner and any effective route the host exposes.

Create a separate desktop-managed worktree with its Local Environment selected.
Place a project-owned setup step before `mask integration run --event worktree-setup
--offline --json`. Record that step, registration and the final filesystem check,
then run the exact named probe in the first thread. If role discovery precedes
setup, retain first-thread support as pending for the build and record the fresh
prepared-checkout result separately. Continue AC05 on a live Antigravity session
with available quota and an authorized Claude personal session. Use exact host
names, hook paths, strict MASK launch and named child provenance in each scope.

The remaining checks record host behavior. Closeout review runtime is the
native `rfc-implementer` self-review.
