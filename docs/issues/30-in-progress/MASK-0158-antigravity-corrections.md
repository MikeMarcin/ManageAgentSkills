---
schema: "implement-rfc.card.v1"
id: "MASK-0158"
title: "Correct Antigravity project discovery and host integration"
status: "In Progress"
rfcs: ["RFC-MASK-0028"]
depends_on: ["MASK-0157"]
priority: "P1"
metadata: {"milestone_plan":{"id":"mask-antigravity-corrections","path":"docs/rfcs/plans/mask-antigravity-corrections/milestone-plan.json"}}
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
