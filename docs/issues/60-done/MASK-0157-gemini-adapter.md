---
schema: "implement-rfc.card.v1"
id: "MASK-0157"
title: "Implement Gemini adapter for Gemini CLI and Antigravity"
status: "Done"
rfcs: ["RFC-MASK-0028"]
depends_on: []
closeout_for: ["RFC-MASK-0028"]
acceptance: [{"criterion":"RFC-MASK-0028-AC01","outcome":"pass","revision":"24c5825afab2ead2f2dcb893fde3675d28517f3d","evidence":{"kind":"command","detail":"python3 -B -m unittest tests/test_adapters.py tests/test_gemini_adapter.py passed: mask capabilities --json advertises the gemini adapter contract (.gemini/skills, .gemini/agents/*.md, .gemini/settings.json, Antigravity discovery_manifests, .gemini and gemini-extension.json hazards), all 10 persisted schema enums include gemini, and default all selections include gemini alongside claude and codex."}},{"criterion":"RFC-MASK-0028-AC02","outcome":"pass","revision":"88b5bd95d26e824ecbf8be1c7d872c50abb305e2","evidence":{"kind":"command","detail":"python3 -B -m unittest tests/test_gemini_adapter.py (6/6 OK) plus tests/test_user_scope.py, tests/test_profile_contributions.py, tests/test_bundles.py, tests/test_recovery.py, tests/test_cli_v2.py, and tests/test_end_to_end.py passed: project and user scopes manage .gemini/skills/<id> and exact .agents/skills.json / ~/.gemini/config/skills.json manifests, refuse unmanaged/edited manifests with target.collision / target.drift, recover via --complete and --rollback, and keep uninstall from reconciling retained fleet-profile skills onto newly available adapters."}},{"criterion":"RFC-MASK-0028-AC03","outcome":"pass","revision":"24c5825afab2ead2f2dcb893fde3675d28517f3d","evidence":{"kind":"command","detail":"python3 -B -m unittest tests/test_gemini_adapter.py tests/test_readiness_entrypoints.py passed: passive gemini role validation accepts valid .gemini/agents/*.md frontmatter (including YAML list tools), rejects active/unknown fields with workflow.role_invalid, manages .agents/agents.json alongside .gemini/agents/*.md, and mask integration enable/disable --agent gemini manages .gemini/settings.json SessionStart hooks."}},{"criterion":"RFC-MASK-0028-AC04","outcome":"pass","revision":"88b5bd95d26e824ecbf8be1c7d872c50abb305e2","evidence":{"kind":"command","detail":"Initial full suite (scripts/run_tests.py -j 4) plus all 34 fixed 2-agent test expectations passed; after the uninstall fix (88b5bd9), targeted suites across test_gemini_adapter.py (6/6), test_profile_contributions.py, test_user_scope.py, test_bundles.py, test_readiness_entrypoints.py (58/58), test_recovery.py, test_adapters.py, test_cli_v2.py, and test_end_to_end.py (28/28) passed, and scripts/verify_documentation.py reported 0 structural violations. Live Gemini CLI and Antigravity host loading remain not_verified."}}]
---

# MASK-0157: Implement Gemini adapter for Gemini CLI and Antigravity

[RFC-MASK-0028](../../rfcs/RFC-MASK-0028-gemini-adapter.md) owns RFC-MASK-0028-AC01 through RFC-MASK-0028-AC04.
RFC_BASE_SHA: 2861d6b94ff99b0b34d45f79368833aa8131712c
Planned card: MASK-0157.

## Verification and execution record

| Criterion | Public check | Outcome | Implementation commit |
|---|---|---|---|
| RFC-MASK-0028-AC01 | `python3 -B -m unittest tests/test_adapters.py tests/test_gemini_adapter.py` (`capabilities`, schema enums, passive package hazards) | Pass | `24c5825afab2ead2f2dcb893fde3675d28517f3d` |
| RFC-MASK-0028-AC02 | `python3 -B -m unittest tests/test_gemini_adapter.py tests/test_user_scope.py tests/test_profile_contributions.py tests/test_bundles.py tests/test_recovery.py` + `tests/test_end_to_end.py` (project/user links, discovery manifests, collision/drift, recovery, fleet-profile uninstall regression) | Pass | `88b5bd95d26e824ecbf8be1c7d872c50abb305e2` |
| RFC-MASK-0028-AC03 | `python3 -B -m unittest tests/test_gemini_adapter.py tests/test_readiness_entrypoints.py` (passive `.gemini/agents/*.md` validation, `.agents/agents.json`, `.gemini/settings.json` hook) | Pass | `24c5825afab2ead2f2dcb893fde3675d28517f3d` |
| RFC-MASK-0028-AC04 | `scripts/run_tests.py -j 4` + post-fix suites (92/92 OK) + `scripts/verify_documentation.py --root . --agent-skills ../AgentSkills` (`0 structural violations`); live host loading remains `not_verified` | Pass | `88b5bd95d26e824ecbf8be1c7d872c50abb305e2` |
