---
schema: "implement-rfc.card.v1"
id: "MASK-0155"
title: "Extend durable directory identity to development-link provenance"
status: "Done"
rfcs: []
depends_on: ["MASK-0154"]
metadata: {"requested":"2026-11-27","origin":"Field report on macOS, MASK 0.3.0: a project with an active development link refused every operation after the Data volume device number changed","baseline":"fbe62ed"}
acceptance: [{"criterion":"AC1","outcome":"pass","revision":"8fa47e89a76afd757092a9500efe632edfd3d670","evidence":{"kind":"command","detail":"New dev-link bindings record c.directory_identity (volume UUID on this macOS Data volume), and the test asserts equality for every recorded copy. validate_dev and the state-v3/pending-v3 schemas accept both the legacy device/inode form and the durable form. The full suite passed with legacy-form fixtures and journals."}},{"criterion":"AC2","outcome":"pass","revision":"8fa47e89a76afd757092a9500efe632edfd3d670","evidence":{"kind":"command","detail":"Through the public `mask status --check`, a durable binding whose recorded device number differs stays ready_dev_link without writing state. A conflicting volume UUID and a replaced inode both refuse with source.identity_mismatch before effects. Each refusal reports the coordinate, the recorded and observed identity and path, and `rebindable`."}},{"criterion":"AC3","outcome":"pass","revision":"8fa47e89a76afd757092a9500efe632edfd3d670","evidence":{"kind":"command","detail":"A legacy binding with a stale device number returns to pinned, and separately re-links the same root, through preview plus exact plan approval; both results record durable identity and status passes. Unregister also retires it. A replaced inode refuses `--to-pinned` and re-linking. An interrupted `--to-pinned` rolls back to the exact state bytes and also completes under the rebind rule."}},{"criterion":"AC4","outcome":"pass","revision":"8fa47e89a76afd757092a9500efe632edfd3d670","evidence":{"kind":"command","detail":"tests/test_dev_link_identity.py has 7 fixture tests through the CLI. Its first six fail on the unmodified claim commit d9ea4ca (4 failures, 2 errors). Renumbering is simulated by rewriting disposable fixture state; native renumbering of a dev link was not exercised. Recovery, state and CLI contract docs are updated, and the documentation gate passes (27 RFCs, 155 cards, 0 violations). The full suite run on the implementation passed 697 tests with 0 failed and 9 skipped (Windows-only cases and one needing a canonical skill fixture). After the final message wording and the unregister test were added, the identity module was rerun: 7/7 OK."}}]
---

# Extend durable directory identity to development-link provenance

RFC-MASK-0027 made registered scopes and their grants survive a macOS volume
device renumbering by comparing canonical path, inode and volume UUID. It left
development-link provenance to a separate contract, and none was written. A dev
binding still records only `st_dev` and `st_ino` of its authoring root and
compares them exactly.

After the Data volume changed from device 16777230 to 16777231, a project with
one development link refused `status`, `install`, `repair`, `skill dev-link
--to-pinned` and same-root re-linking with `source.identity_mismatch`, without
details. The only exits from the development link were therefore blocked.

Apply RFC-MASK-0027's identity rule to development bindings:

- Record the authoring root's durable directory identity on new and re-linked
  bindings, using the shared observation and comparison.
- Ordinary observation accepts a durable binding across a device change and
  refuses a changed canonical path, inode, package path or conflicting volume.
- In an explicit `skill dev-link` operation, check the binding being replaced or
  returned to pinned with the reviewed rebind rule. A legacy binding then has a
  previewed, exactly approved exit; a known replacement still refuses.
- Keep the error code; report the coordinate and recorded and observed identity.

Acceptance:

- AC1: New and re-linked bindings record durable identity; state validation,
  schemas and recovery accept the legacy device/inode form and the durable form.
- AC2: Ordinary use accepts a durable binding after renumbering and refuses a
  changed inode, package path or conflicting volume UUID before consumer
  effects, with identity details.
- AC3: A legacy binding renumbered after restart can be returned to pinned or
  re-linked to the same approved root through preview and exact approval;
  the result records durable identity, and an inode replacement refuses.
- AC4: Disposable-fixture tests drive these cases through the CLI; contract and
  recovery documentation describe the behavior; focused suites pass.

Consumer projects are out of scope.
