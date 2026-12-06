---
id: "RFC-MASK-0028"
title: "Gemini adapter for Antigravity"
status: "Auto-Verified"
---

# Gemini adapter for Antigravity (App and CLI)

Add one audited built-in `gemini` adapter to MASK targeting Antigravity (App and CLI), enabled alongside `claude` and `codex` in default `"all"` selections.

## Scope and layout

| Surface | Project path | User path | Host consumer |
|---|---|---|---|
| Skill links | `.gemini/skills/<id>` | `~/.gemini/skills/<id>` | Personal Antigravity CLI discovery and MASK link ownership |
| Pinned project payloads | `.mask/antigravity/v1/<payload-sha256>/payload/<id>` | Machine store | Project Antigravity manifest |
| Skill discovery manifest | `.agents/skills.json` | `~/.gemini/config/skills.json` | Antigravity App and CLI |
| Native roles | `.agents/agents/<name>.md` | `~/.gemini/config/agents/<name>.md` | Antigravity App and CLI |
| Startup hook config | `.agents/hooks.json` | `~/.gemini/config/hooks.json` | Antigravity App and CLI |

Using `.gemini/skills/<id>` as the managed symlink path keeps `gemini` distinct from `codex` (`.agents/skills/<id>`) and `claude` (`.claude/skills/<id>`), preserving MASK's unique-path link ownership map and the renderer's package path.

## Antigravity discovery manifests

Antigravity reads project discovery manifests relative to the checkout. Antigravity CLI 1.5.2 and later skips entries that resolve outside the workspace or repository, including symlink escapes. Personal manifests may name absolute directories in the machine store. [Antigravity CLI changelog](https://antigravity.google/docs/changelog#v152) · [Discovery manifests](https://antigravity.google/docs/customization-discovery#discovery-manifests)

- MASK materializes a pinned project Antigravity skill from verified, exact locked bytes in a checkout-local content-addressed store. This is its project discovery layout. The personal scope uses its existing machine-store targets. A manifest entry names the exact parent of the package and `include_only` names the selected package basenames.
- Approved development packages inside the checkout can appear in the project manifest by their actual directory names. A development package outside the checkout or at its root is omitted with a diagnostic when other selected hosts can still use it. The development operation refuses if only Antigravity is selected for that skill.
- When no `gemini` skills remain deployed, MASK removes the owned manifest file (or releases ownership cleanly if already missing on disk).
- Ownership is recorded in `state.json` under optional `discovery_manifests` (`relative -> {agent, kind, sha256}`) and journaled in `pending.json` with atomic write/unlink and rollback/complete recovery.
- An existing unmanaged manifest refuses with `target.collision`; an owned manifest edited outside MASK refuses with `target.drift`. Link adoption adopts only the requested symlink and never silently claims an unmanaged manifest. MASK never overwrites unmanaged or modified manifests.
- Upgrades, uninstall and rollback leave unreferenced verified project cache artifacts available for reuse. They are outside Antigravity's standard discovery directories. Add `/.mask/antigravity/` to the checkout's ignore rules.

## Native role validation, host hooks, and package hazards

- `mask_adapters.py` marks `.gemini` as a hazardous component and `mcp_config.json` / `gemini-extension.json` alongside `.mcp.json` / `mcp.json` as hazardous files for passive packages.
- `mask_workflow.py` validates `gemini` native role files (`.agents/agents/<name>.md` project, `~/.gemini/config/agents/<name>.md` user) against the supported passive configuration. It requires string `name` and `description`, checks boolean `mainAgent` and `subagent`, model tiers, sandboxed or disabled `commandExecutionPolicy`, tool names such as `grep_search`, and relative paths in `skills`. Active configuration or unsupported values refuse with `workflow.role_invalid`.
- `mask_integration.py` manages Antigravity `hooks.json` (`.agents/hooks.json` project, `~/.gemini/config/hooks.json` user) using a named `"mask-readiness"` entry with a flat `SessionStart` command handler (`timeout: 45` seconds) and Antigravity `injectSteps` context. Blocked readiness reports a warning without marking `agy` headless turns errored. `mask launch --agent gemini` starts `agy` after readiness.
- Persisted JSON schemas (`schemas/*.json`) include `"gemini"` in all adapter enums and optional `discovery_manifests` on v3 state records and journals.

## Implementation acceptance

- **RFC-MASK-0028-AC01** — `mask capabilities --json` advertises the `gemini` adapter contract (`.gemini/skills`, `.agents/agents/*.md` / `~/.gemini/config/agents/*.md`, `.agents/hooks.json` / `~/.gemini/config/hooks.json`, Antigravity `discovery_manifests.skills`, and `.gemini`/`mcp_config.json`/`gemini-extension.json` hazards), all persisted schema enums include `"gemini"`, and default `"all"` selections include `gemini` alongside `claude` and `codex`.
- **RFC-MASK-0028-AC02** — Installing, upgrading, pinning, dev-linking (including aliased package directories), adopting, and uninstalling skills in disposable project and user scopes creates, updates, and removes `.gemini/skills/<id>` symlinks and exact owned `.agents/skills.json` / `~/.gemini/config/skills.json` manifests. Pinned project manifests resolve to verified checkout-local packages. Unmanaged or edited manifests refuse with `target.collision` / `target.drift`, link adoption preserves unmanaged manifests, uninstall releases already-missing manifests and leaves retained pre-Gemini skills untouched, and interrupted operations recover cleanly via `mask recover --complete` and `--rollback`.
- **RFC-MASK-0028-AC03** — Passive `gemini` native role validation enforces Antigravity frontmatter/tools on `.agents/agents/*.md` and `~/.gemini/config/agents/*.md`, rejects active/unknown/unsupported fields and tool names, deploys/removes roles cleanly, and `mask integration enable --agent gemini` manages `.agents/hooks.json` / `~/.gemini/config/hooks.json` `SessionStart` hooks with Antigravity `injectSteps` output.
- **RFC-MASK-0028-AC04** — Full `ManageAgentSkills` test suite and documentation gate (`scripts/run_tests.py`, `scripts/verify_documentation.py`) pass with updated guides and zero regressions.

The original adapter closeout is [MASK-0157](../issues/60-done/MASK-0157-gemini-adapter.md). The project discovery and host integration correction is [MASK-0158](../issues/60-done/MASK-0158-antigravity-corrections.md).
