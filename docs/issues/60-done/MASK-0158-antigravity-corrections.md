---
schema: "implement-rfc.card.v1"
id: "MASK-0158"
title: "Correct Antigravity project discovery and host integration"
status: "Done"
rfcs: ["RFC-MASK-0028"]
depends_on: ["MASK-0157"]
priority: "P1"
metadata: {"milestone_plan":{"id":"mask-antigravity-corrections","path":"docs/rfcs/plans/mask-antigravity-corrections/milestone-plan.json"}}
acceptance: [{"criterion":"MASK-0158:*","outcome":"pass","revision":"ee02c641dfd4088c8dabdf7ec88abd15662aba6e","evidence":{"kind":"command","detail":"Verified on macOS through the public MASK CLI in disposable repositories. The exact locked payload remains active through install, hold, upgrade, offline repair and removal. Personal discovery and legacy Gemini CLI files keep their existing behavior. Native Antigravity loading remains unverified."}},{"criterion":"antigravity-project-and-host:exit:1","outcome":"pass","revision":"ee02c641dfd4088c8dabdf7ec88abd15662aba6e","evidence":{"kind":"command","detail":"Public baseline repro used original b17eb8b to install, observed an external absolute manifest, and used repair --offline on the candidate. The repaired manifest resolves the exact selected package inside the checkout, with identical lock bytes and the legacy setting preserved. The adapter suite covered in-checkout aliases, outside-checkout diagnostics and personal scope."}},{"criterion":"antigravity-project-and-host:exit:2","outcome":"pass","revision":"ee02c641dfd4088c8dabdf7ec88abd15662aba6e","evidence":{"kind":"command","detail":"The Antigravity and related focused matrix selected 68 tests, with 4 platform or optional-fixture skips and 64 passes after the corrected linear-read assertion passed its isolated rerun. Project collision, pin, missing-artifact and tamper checks passed. A public install crash completed from the journal, and rollback after manifest publication restored the prior manifest and reported the verified unreferenced cache artifact. Two context-fixture reruns and all 13 line-ending tests passed after fixes."}},{"criterion":"antigravity-project-and-host:exit:3","outcome":"pass","revision":"ee02c641dfd4088c8dabdf7ec88abd15662aba6e","evidence":{"kind":"command","detail":"The real MASK CLI launched a disposable agy stand-in with the selected workspace and literal arguments after readiness. The public startup hook emitted a system context warning with no error step. Supported role types and grep_search passed, and malformed or active metadata refused. The canonical AgentSkills bundle smoke deployed nine generated Antigravity roles using MASK 270289e with no claim of native host loading."}}]
---

# MASK-0158: Correct Antigravity project discovery and host integration

Start with project skill discovery. Antigravity CLI skips project manifest entries
that resolve outside the workspace or its Git repository. Deploy exact selections
through a host-supported project layout while preserving project and user scope,
ownership checks and recovery. The target remains `gemini` in the MASK contract.

Use `agy` for launch, validate the supported Antigravity role fields and tool
names, and keep startup readiness warnings non-fatal in headless sessions.
Gemini CLI migration is out of scope.

Verify project discovery and lifecycle with disposable projects and local taps.
Exercise collision protection, upgrades, uninstall and interrupted transactions.
Check launch, role validation and hook output through the public program paths.
