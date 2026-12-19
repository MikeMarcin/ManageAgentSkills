---
schema: "implement-rfc.card.v1"
id: "MASK-0162"
title: "Keep linked worktree role reuse current after reviewed source setup"
status: "In Progress"
rfcs: []
depends_on: []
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
