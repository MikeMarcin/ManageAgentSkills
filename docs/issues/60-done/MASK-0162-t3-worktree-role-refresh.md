---
schema: "implement-rfc.card.v1"
id: "MASK-0162"
title: "Keep linked worktree role reuse current after reviewed source setup"
status: "Done"
rfcs: []
depends_on: []
acceptance: [{"criterion":"AC1","revision":"cc53f7c90bfb721b84fc43f60e5ecc6e9d67b7a7","outcome":"pass","evidence":{"kind":"observation","detail":"On macOS, tests.test_worktree_roles exercised the reviewed repair and upgrade paths with local bare taps. An input-only change refreshed two unchanged sets. A sibling restored the new lock and roles without launching setup. Repeating the event made no changes."}},{"criterion":"AC2","revision":"cc53f7c90bfb721b84fc43f60e5ecc6e9d67b7a7","outcome":"pass","evidence":{"kind":"observation","detail":"Public CLI fixtures rejected the stale plan after revocation. A different generator result left the previous approval intact. An unselected skill, a changed package and a sibling without its own grant received no automatic refresh. The worktree event reported the input path in human and JSON output."}},{"criterion":"AC3","revision":"cc53f7c90bfb721b84fc43f60e5ecc6e9d67b7a7","outcome":"pass","evidence":{"kind":"observation","detail":"39 selected CLI, integration, worktree, repair, upgrade and presentation tests passed with Python 3.14, none skipped. The qualification guard observed six unchanged live files. The T3 command failed with exit 4 in two disposable linked checkouts before refreshing their existing sets, then passed both filesystem checks and no-op repeats. Four project previews passed. No new agent session was launched. Direct self-review."}}]
---

# Keep linked worktree role reuse current after reviewed source setup

Baseline `a968cc6c7299f5a35d8ef3dc8edd37b3d62b1a51`. T3 Code ran the
offline worktree event successfully up to role restoration. Routine changes
to the project's RFC link inventory invalidated the input digest cached for
all three hosts, even when reviewed source setup reproduced the same roles.

- AC1. Include an exact, conditional refresh in the source task review when
  only the inputs of an already approved reusable role set have changed.
  Require successful source setup and the same verified role bytes, package,
  targets and repository authority before updating the cached set.
- AC2. Keep event matching exact. Stale approvals, changed role output,
  unapproved siblings and revoked grants must never gain reuse through the
  refresh. Preserve the separate approval path and offline behavior.
- AC3. Exercise the public CLI on disposable linked checkouts, including
  repeat setup and source review. Document the T3 recovery path.
