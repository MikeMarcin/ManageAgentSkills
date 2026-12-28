---
schema: "implement-rfc.card.v1"
id: "MASK-0164"
title: "Share a MASK fleet controller identity across two machines"
status: "In Progress"
rfcs: []
depends_on: []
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
