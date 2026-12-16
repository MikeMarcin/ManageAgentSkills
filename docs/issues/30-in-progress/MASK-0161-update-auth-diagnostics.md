---
schema: "implement-rfc.card.v1"
id: "MASK-0161"
title: "Explain Git authentication failures during mask update"
status: "In Progress"
rfcs: []
depends_on: []
---

# Explain Git authentication failures during mask update

Baseline `b8b86b385cb6f80d95ac22e9ab189c93d2736c67`. The owner saw
`operation: -c` alongside a successful tap fetch when the SSH agent refused
to sign for the MASK program repository.

- AC1. Identify the failed program fetch and give specific, actionable guidance
  for an SSH agent refusal. Distinguish other authentication failures.
- AC2. Preserve tap results, exit status and structured error reporting. Show
  the Git subcommand without echoing credentials, raw stderr or option values.
- AC3. Exercise human and JSON output with disposable fixtures and check
  that no program update is applied on failure.
