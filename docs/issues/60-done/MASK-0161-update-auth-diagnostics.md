---
schema: "implement-rfc.card.v1"
id: "MASK-0161"
title: "Explain Git authentication failures during mask update"
status: "Done"
rfcs: []
depends_on: []
acceptance: [{"criterion":"AC1","revision":"ddfb97d571184a721d3c4fd044cf5a76b246370f","outcome":"pass","evidence":{"detail":"Disposable Windows CLI update identified the ManageAgentSkills program and the SSH signing refusal and suggested ssh-add -l. Separate checks handled a rejected key and a Git credential failure. Commit signing refusal remained git.failed.","kind":"observation"}},{"criterion":"AC2","revision":"ddfb97d571184a721d3c4fd044cf5a76b246370f","outcome":"pass","evidence":{"detail":"The original fixture reproduced -c before the fix. Afterward human and JSON output reported fetch, git.auth_required, exit 5, a successful agentskills tap and preserved state. No fixture key path, secret config value or raw credential appeared.","kind":"observation"}},{"criterion":"AC3","revision":"ddfb97d571184a721d3c4fd044cf5a76b246370f","outcome":"pass","evidence":{"detail":"tests.test_refresh_v2 and two targeted SubprocessTests passed (5 distinct tests). The affected three tests passed again with the final SSH matcher. HEAD stayed unchanged on refusal. The extra POSIX-only transport fallback fixture skipped on Windows. Direct self-review, no delegation or live setup. The default role reported setup_required, so direct mode was used for this standalone fix.","kind":"observation"}}]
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
