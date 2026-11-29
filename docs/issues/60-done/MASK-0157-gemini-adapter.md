---
schema: "implement-rfc.card.v1"
id: "MASK-0157"
title: "Implement Gemini adapter for Antigravity (App and CLI)"
status: "Done"
rfcs: ["RFC-MASK-0028"]
depends_on: []
closeout_for: ["RFC-MASK-0028"]
acceptance: [{"criterion":"RFC-MASK-0028-AC01","outcome":"pass","revision":"3187406f1b04a38a5266d7a7f014c46ca0d52a24","evidence":{"kind":"command","detail":"python3 -B -m unittest tests/test_adapters.py tests/test_gemini_adapter.py passed on macOS: mask capabilities --json advertises the Antigravity-only gemini adapter contract (.gemini/skills, .agents/agents/*.md project / ~/.gemini/config/agents/*.md user, .agents/hooks.json / ~/.gemini/config/hooks.json, Antigravity discovery_manifests.skills, .gemini / mcp_config.json / gemini-extension.json hazards), all 10 persisted schema enums include gemini, and default all selections include gemini alongside claude and codex."}},{"criterion":"RFC-MASK-0028-AC02","outcome":"pass","revision":"3187406f1b04a38a5266d7a7f014c46ca0d52a24","evidence":{"kind":"command","detail":"Verified on macOS across tests/test_gemini_adapter.py (10/10 OK), tests/test_user_scope.py, and tests/test_recovery.py: project and user scopes manage .gemini/skills/<id> and exact .agents/skills.json / ~/.gemini/config/skills.json manifests (with resolved target.name for aliased dev-links), link adopt preserves unmanaged post-preview manifests, uninstall releases already-missing manifests and leaves retained fleet-profile skills untouched, edited manifests refuse with target.drift, and interrupted operations recover cleanly (Windows not exercised)."}},{"criterion":"RFC-MASK-0028-AC03","outcome":"pass","revision":"3187406f1b04a38a5266d7a7f014c46ca0d52a24","evidence":{"kind":"command","detail":"Verified on macOS across tests/test_gemini_adapter.py, tests/test_host_integration.py, tests/test_setup.py, and tests/test_readiness_entrypoints.py: passive gemini native role validation enforces Antigravity frontmatter and tool allowlists on .agents/agents/*.md (project) and ~/.gemini/config/agents/*.md (user) without .gemini/agents/ or .agents/agents.json; mask integration enable/disable --agent gemini manages Antigravity .agents/hooks.json / ~/.gemini/config/hooks.json named mask-readiness SessionStart hooks with timeout=45s and injectSteps protojson output while preserving user hooks and Claude behavior. Live host loading remains not_verified."}},{"criterion":"RFC-MASK-0028-AC04","outcome":"pass","revision":"3187406f1b04a38a5266d7a7f014c46ca0d52a24","evidence":{"kind":"command","detail":"Post-refactor focused suites on macOS passed: test_gemini_adapter.py + test_adapters.py + test_host_integration.py (22/22 OK), test_user_scope.py + test_setup.py + test_readiness_entrypoints.py + test_recovery.py (46/46 OK), paired AgentSkills 54daa58 verify_rfc_bundle.py, verify_mask_examples.py (2/2 OK), and test_strategy_mask_public.py (1/1 OK), plus scripts/verify_documentation.py (0 structural violations). Windows and live Antigravity host loading were not exercised."}}]
---

# MASK-0157: Implement Gemini adapter for Antigravity (App and CLI)

The verification below records the original adapter. [MASK-0158](MASK-0158-antigravity-corrections.md) records the checkout-local discovery and host integration correction.

[RFC-MASK-0028](../../rfcs/RFC-MASK-0028-gemini-adapter.md) owns RFC-MASK-0028-AC01 through RFC-MASK-0028-AC04.
RFC_BASE_SHA: 2861d6b94ff99b0b34d45f79368833aa8131712c
Planned card: MASK-0157.

## Verification and execution record

| Criterion | Public check | Outcome | Implementation commit |
|---|---|---|---|
| RFC-MASK-0028-AC01 | `python3 -B -m unittest tests/test_adapters.py tests/test_gemini_adapter.py` (`capabilities` Antigravity-only contract, schema enums, passive package hazards; macOS) | Pass | `3187406f1b04a38a5266d7a7f014c46ca0d52a24` |
| RFC-MASK-0028-AC02 | `test_gemini_adapter.py`, `test_user_scope.py`, `test_recovery.py`: project/user `.gemini/skills/<id>` + `.agents/skills.json` / `~/.gemini/config/skills.json`, aliased dev-link `target.name`, unmanaged-manifest preservation on `adopt`, missing-manifest release on `uninstall`, fleet-profile uninstall isolation (`88b5bd9`), drift protection (macOS; Windows not exercised) | Pass | `3187406f1b04a38a5266d7a7f014c46ca0d52a24` |
| RFC-MASK-0028-AC03 | `test_gemini_adapter.py`, `test_host_integration.py`, `test_setup.py`, `test_readiness_entrypoints.py`: Antigravity `.agents/agents/*.md` and `~/.gemini/config/agents/*.md` validation/deployment, `.agents/hooks.json` / `~/.gemini/config/hooks.json` `mask-readiness` `SessionStart` hook (`timeout: 45` s, `injectSteps` output) with Claude intact (macOS; live host loading `not_verified`) | Pass | `3187406f1b04a38a5266d7a7f014c46ca0d52a24` |
| RFC-MASK-0028-AC04 | Focused MASK suites (22/22 + 46/46 OK on macOS), paired `AgentSkills 54daa58` `verify_rfc_bundle.py`, `verify_mask_examples.py` (2/2), `test_strategy_mask_public.py` (1/1), and `scripts/verify_documentation.py --root . --agent-skills ../AgentSkills` (`0 structural violations`); Windows and live host loading not exercised | Pass | `3187406f1b04a38a5266d7a7f014c46ca0d52a24` |
