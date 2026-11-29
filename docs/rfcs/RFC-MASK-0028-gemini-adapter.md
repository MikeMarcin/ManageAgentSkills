---
id: "RFC-MASK-0028"
title: "Gemini adapter for Gemini CLI and Antigravity"
status: "Implementing"
---

# Gemini adapter for Gemini CLI and Antigravity

Add one audited built-in `gemini` adapter to MASK covering both Gemini CLI and Antigravity, enabled alongside `claude` and `codex` in default `"all"` selections.

## Scope and layout

| Surface | Project path | User path | Host consumer |
|---|---|---|---|
| Skill links | `.gemini/skills/<id>` | `~/.gemini/skills/<id>` | Gemini CLI |
| Skill discovery manifest | `.agents/skills.json` | `~/.gemini/config/skills.json` | Antigravity |
| Native roles | `.gemini/agents/<name>.md` | `~/.gemini/agents/<name>.md` | Gemini CLI and Antigravity |
| Agent discovery manifest | `.agents/agents.json` | `~/.gemini/config/agents.json` | Antigravity |
| Startup hook config | `.gemini/settings.json` | `~/.gemini/settings.json` | Gemini CLI |

Using `.gemini/skills/<id>` as the managed symlink path keeps `gemini` distinct from `codex` (`.agents/skills/<id>`) and `claude` (`.claude/skills/<id>`), preserving MASK's unique-path link ownership map without copy fallbacks.

## Antigravity discovery manifests

Antigravity skips directory-level symlinks under workspace `.agents/skills/` and uses JSON discovery manifests (`skills.json` and `agents.json`) to register external directories.

- When `gemini` has deployed skills in a registered scope, MASK manages `.agents/skills.json` (project) or `~/.gemini/config/skills.json` (user). Each entry names the exact parent directory of the skill payload (store payload dir or approved dev-link parent) with `include_only` set to the selected skill IDs in that directory, sorted deterministically.
- When `gemini` has deployed native roles in `.gemini/agents/`, MASK manages `.agents/agents.json` (project, `path: ".gemini/agents"`) or `~/.gemini/config/agents.json` (user, absolute path to `<user-root>/.gemini/agents`).
- When no `gemini` skills (or roles) remain deployed, MASK removes the owned manifest file.
- Ownership is recorded in `state.json` under optional `discovery_manifests` (`relative -> {agent, kind, sha256}`) and journaled in `pending.json` with atomic write/unlink and rollback/complete recovery.
- An existing unmanaged manifest refuses with `target.collision`; an owned manifest edited outside MASK refuses with `target.drift`. MASK never overwrites unmanaged or modified manifests.

## Native role validation and package hazards

- `mask_adapters.py` marks `.gemini` as a hazardous component and `gemini-extension.json` alongside `.mcp.json`/`mcp.json` as hazardous files for passive packages.
- `mask_workflow.py` validates `gemini` native role files (`.gemini/agents/<name>.md`) as UTF-8 Markdown with passive YAML frontmatter accepting `name`, `description`, `model`, `max_turns`, `maxTurns`, `tools` (scalar or YAML string list), `mainAgent`, `subagent`, and `permissionMode`, extracting `model` as the configured route fact. Unknown or active fields (`hooks`, `mcp`, etc.) are refused with `workflow.role_invalid`.
- Persisted JSON schemas (`schemas/*.json`) include `"gemini"` in all adapter enums and allow optional `discovery_manifests` on v3 state records and journals.

## Implementation acceptance

- **RFC-MASK-0028-AC01** — `mask capabilities --json` advertises the `gemini` adapter contract (`.gemini/skills`, `.gemini/agents/*.md`, `.gemini/settings.json`, Antigravity `discovery_manifests`, and `.gemini`/`gemini-extension.json` hazards), all persisted schema enums include `"gemini"`, and default `"all"` selections include `gemini` alongside `claude` and `codex`.
- **RFC-MASK-0028-AC02** — Installing, upgrading, pinning, dev-linking, and uninstalling skills in disposable project and user scopes creates, updates, and removes `.gemini/skills/<id>` symlinks and exact owned `.agents/skills.json` / `~/.gemini/config/skills.json` manifests. Unmanaged or edited manifests refuse with `target.collision` / `target.drift`, and interrupted operations recover cleanly via `mask recover --complete` and `--rollback`.
- **RFC-MASK-0028-AC03** — Passive `gemini` native role validation accepts valid `.gemini/agents/*.md` frontmatter (including YAML list `tools`), rejects active/unknown fields, deploys/removes `.gemini/agents/*.md` alongside owned `.agents/agents.json` / `~/.gemini/config/agents.json`, and `mask integration enable --agent gemini` manages `.gemini/settings.json` `SessionStart` hooks.
- **RFC-MASK-0028-AC04** — Full `ManageAgentSkills` test suite and documentation gate (`scripts/run_tests.py`, `scripts/verify_documentation.py`) pass with updated guides and zero regressions.

Closeout: [MASK-0157](../issues/30-in-progress/MASK-0157-gemini-adapter.md).
