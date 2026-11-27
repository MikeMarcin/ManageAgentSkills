---
schema: "implement-rfc.card.v1"
id: "MASK-0155"
title: "Extend durable directory identity to development-link provenance"
status: "In Progress"
rfcs: []
depends_on: ["MASK-0154"]
metadata: {"requested":"2026-11-27","origin":"Field report on macOS, MASK 0.3.0: a project with an active development link refused every operation after the Data volume device number changed","baseline":"fbe62ed"}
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
