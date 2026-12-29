---
schema: "implement-rfc.card.v1"
id: "MASK-0165"
title: "Distinguish fleet package currency from published project convergence"
status: "Done"
rfcs: ["RFC-MASK-0025"]
depends_on: ["MASK-0151"]
acceptance: [{"criterion":"AC1","outcome":"pass","revision":"07b8d43a7011e602a3c0a76f5757c6adb8360943","evidence":{"kind":"observation","detail":"Signed CLI fixtures exposed a missing bundle member on an obsolete default, independently current pins, missing deployment and competing choices without changing feature or dirty controls. The original fast-forward and cherry-pick fixture preserved staging."}},{"criterion":"AC2","outcome":"pass","revision":"07b8d43a7011e602a3c0a76f5757c6adb8360943","evidence":{"kind":"observation","detail":"A disposable origin and two granted primaries established publication, exact lock and deployment independently. Unpublished changes with matching controls, offline peers, ungranted scopes and changed branches prevented a match. An explicit feature exception was visible."}},{"criterion":"AC3","outcome":"pass","revision":"07b8d43a7011e602a3c0a76f5757c6adb8360943","evidence":{"kind":"observation","detail":"All 25 tests in tests.test_fleet_maintenance, tests.test_fleet_setup and tests.test_fleet_rpc passed, including fresh registration, reviewed repair, idempotence, denied authority, profile composition, recovery and signed replay. Reviewed operator and CLI contract documentation."}}]
---

# Distinguish fleet package currency from published project convergence

Follow-up to MASK-0151. Source base `eaa4ff2cbb4f46e2e79409a7e2f085f892373554`.

- AC1. Surface divergent declarations, bundle membership, locks, local readiness
  and Git state even with zero upgrades. Preserve independent no-ops, pins,
  contributions, feature work and device authority.
- AC2. Compare named primaries with a reviewed published project, including
  missing, ungranted, offline, unknown and excepted scopes. Do not elect a
  stale checkout by order or report unpublished controls as converged.
- AC3. Exercise the signed CLI with disposable origins, restoration, failure
  and repeat checks. Document review, publication and exact propagation.

Production rollout and companion guidance are separate authorized work.
