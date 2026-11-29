---
id: "RFC-MASK-0028"
title: "Gemini adapter for Gemini CLI and Antigravity"
status: "Auto-Verified"
---

# Gemini adapter for Gemini CLI and Antigravity

Add one audited built-in `gemini` adapter to MASK covering both Gemini CLI and Antigravity, enabled alongside `claude` and `codex` in default `"all"` selections.

## Scope and layout

| Surface | Project path | User path | Host consumer |
|---|---|---|---|
| Skill links | `.gemini/skills/<id>` | `~/.gemini/skills/<id>` | Gemini CLI |
| Skill discovery manifest | `.agents/skills.json` | `~/.gemini/config/skills.json` | Antigravity |
| Native roles (Gemini CLI) | `.gemini/agents/<name>.md` | `~/.gemini/agents/<name>.md` | Gemini CLI |
| Native roles (Antigravity surface) | `.agents/agents/<name>.md` | `~/.gemini/config/agents/<name>.md` | Antigravity |
| Startup hook config | `.gemini/settings.json` | `~/.gemini/settings.json` | Gemini CLI |

Using `.gemini/skills/<id>` as the managed symlink path keeps `gemini` distinct from `codex` (`.agents/skills/<id>`) and `claude` (`.claude/skills/<id>`), preserving MASK's unique-path link ownership map without copy fallbacks.

## Antigravity discovery manifests

Antigravity skips directory-level symlinks under workspace `.agents/skills/` and uses JSON discovery manifests (`skills.json`) to register external skill directories, while natively discovering custom agents under `.agents/agents/<name>.md` (project) and `~/.gemini/config/agents/<name>.md` (user).

- When `gemini` has deployed skills in a registered scope, MASK manages `.agents/skills.json` (project) or `~/.gemini/config/skills.json` (user). Each entry names the exact parent directory of the resolved skill payload (store payload dir or approved dev-link parent) with `include_only` set to the resolved directory basenames (`target.name`) in that parent, sorted deterministically.
- When no `gemini` skills remain deployed, MASK removes the owned manifest file (or releases ownership cleanly if already missing on disk).
- Ownership is recorded in `state.json` under optional `discovery_manifests` (`relative -> {agent, kind, sha256}`) and journaled in `pending.json` with atomic write/unlink and rollback/complete recovery.
- An existing unmanaged manifest refuses with `target.collision`; an owned manifest edited outside MASK refuses with `target.drift`. Link adoption adopts only the requested symlink and never silently claims an unmanaged manifest. MASK never overwrites unmanaged or modified manifests.

## Native role validation, host hooks, and package hazards

- `mask_adapters.py` marks `.gemini` as a hazardous component and `gemini-extension.json` alongside `.mcp.json`/`mcp.json` as hazardous files for passive packages.
- `mask_workflow.py` validates `gemini` native role files per host surface:
  - Default Gemini CLI surface (`.gemini/agents/<name>.md`): strict Gemini CLI `localAgentSchema` passive fields (`kind`, `name`, `description`, `display_name`, `model`, `temperature`, `max_turns`, `timeout_mins`, `tools`) and Gemini CLI built-in tool names.
  - Companion `antigravity` surface (`.agents/agents/<name>.md` / `~/.gemini/config/agents/<name>.md`, declared via optional `"surface": "antigravity"`): Antigravity custom agent passive fields (`name`, `description`, `model`, `mainAgent`, `subagent`, `permissionMode`, `commandExecutionPolicy`, `tools`, `skills`) and Antigravity tool names.
  - Unknown, active (`hooks`, `mcp_servers`, `mcpServers`, `plugins`), or cross-host fields/tools are refused with `workflow.role_invalid`.
- `mask_integration.py` generates Gemini CLI `SessionStart` hooks with wildcard trigger matching (`matcher: "*"`) and millisecond timeouts (`timeout: 45000`), leaving Claude/Codex hook configuration intact.
- Persisted JSON schemas (`schemas/*.json`) include `"gemini"` in all adapter enums, optional `surface` on `native_roles`, and optional `discovery_manifests` on v3 state records and journals.

## Implementation acceptance

- **RFC-MASK-0028-AC01** — `mask capabilities --json` advertises the `gemini` adapter contract (`.gemini/skills`, `.gemini/agents/*.md`, companion `antigravity` role surface at `.agents/agents/*.md` / `~/.gemini/config/agents/*.md`, `.gemini/settings.json`, Antigravity `discovery_manifests.skills`, and `.gemini`/`gemini-extension.json` hazards), all persisted schema enums include `"gemini"`, and default `"all"` selections include `gemini` alongside `claude` and `codex`.
- **RFC-MASK-0028-AC02** — Installing, upgrading, pinning, dev-linking (including aliased package directories), adopting, and uninstalling skills in disposable project and user scopes creates, updates, and removes `.gemini/skills/<id>` symlinks and exact owned `.agents/skills.json` / `~/.gemini/config/skills.json` manifests. Unmanaged or edited manifests refuse with `target.collision` / `target.drift`, link adoption preserves unmanaged manifests, uninstall releases already-missing manifests and leaves retained pre-Gemini skills untouched, and interrupted operations recover cleanly via `mask recover --complete` and `--rollback`.
- **RFC-MASK-0028-AC03** — Passive `gemini` native role validation enforces strict Gemini CLI frontmatter/tools on `.gemini/agents/*.md` and Antigravity frontmatter/tools on `.agents/agents/*.md` / `~/.gemini/config/agents/*.md`, rejects active/unknown/cross-host fields, deploys/removes both surfaces cleanly, and `mask integration enable --agent gemini` manages `.gemini/settings.json` `SessionStart` hooks with Gemini CLI trigger matching and millisecond timeouts.
- **RFC-MASK-0028-AC04** — Full `ManageAgentSkills` test suite and documentation gate (`scripts/run_tests.py`, `scripts/verify_documentation.py`) pass with updated guides and zero regressions.

Closeout: [MASK-0157](../issues/60-done/MASK-0157-gemini-adapter.md).
