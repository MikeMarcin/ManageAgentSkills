---
schema: "implement-rfc.card.v1"
id: "MASK-0164"
title: "Share a MASK fleet controller identity across two machines"
status: "Done"
rfcs: []
depends_on: []
acceptance: [{"criterion":"MASK-0164-AC01","outcome":"pass","revision":"f332d3eff8c1163bab3b21fe81c5bdbdb327f5c4","evidence":{"kind":"observation","detail":"Public subprocess CLI and real OpenSSH signatures in tests.test_fleet_shared_controller verify reviewed join, explicit device admission, original device/grant identity, primary and auxiliary namespace verification, marked and unmarked key substitution refusal, scope refusal, and device revocation with continued primary operation."}},{"criterion":"MASK-0164-AC02","outcome":"pass","revision":"f332d3eff8c1163bab3b21fe81c5bdbdb327f5c4","evidence":{"kind":"observation","detail":"Disposable bare Git and real signed history in tests.test_fleet_shared_controller verify separate endpoints, continued primary operations, legacy primary history, shared portable delivery, prefix-bound historical revocation, rejection of a later auxiliary signature, stale snapshot and stale approval refusal, and offline admission anchored to the primary observation and matched online. Exact source candidate passed 15 control, receipt, runner and shared-controller tests."}},{"criterion":"MASK-0164-AC03","outcome":"pass","revision":"f332d3eff8c1163bab3b21fe81c5bdbdb327f5c4","evidence":{"kind":"observation","detail":"Same-home enrollment rejects mixed transport flags and unenrolled auxiliary signers, executes a signed rollout through stdio, verifies the device receipt and preserves the separate local skill contribution. RPC transport tests retain the framed input and pinned SSH boundaries. The enrollment, rollout and CLI guides document the covered workflow."}}]
---

# Share a MASK fleet controller identity across two machines

Standalone extension of [fleet enrollment](../../rfcs/RFC-MASK-0012-fleet-enrollment-and-transport.md)
and [signed desired rollouts](../../rfcs/RFC-MASK-0013-fleet-rollouts-and-continuous-sync.md).
Mandate revision 2 authorizes independent M5 operation with continued M4 access.
Source base: `ef3ba7e117389b19a27a9d96faeb7cad7e3560eb`.

- MASK-0164-AC01: Review joining the existing logical controller with a second local
  key and explicitly admitting or revoking it on each device. Exercise primary,
  auxiliary, unknown and revoked signers without changing existing device grants.
- MASK-0164-AC02: Read one authenticated Git history with both keys, pin the
  admitted history prefix on local revocation, and use each controller's
  reviewed endpoint with frozen device identity and authority.
- MASK-0164-AC03: Review and exercise same-home enrollment using the signed RPC
  path and reject conflicting SSH options. Document the workflow and limits.

Use subprocess CLI, real OpenSSH signing and disposable home and Git fixtures
for acceptance. Live deployment and live host checks belong to the coordinator.
