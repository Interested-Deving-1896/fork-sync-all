# FSA lifecycle contracts — Phase 1

This contract set provides offline, provider-neutral record shapes for four lifecycle concerns. It is deliberately **not** a provider client, registry, scheduler, mutation engine, checkpoint store, or authorization system.

## Ownership boundaries

- Enrollment records describe proposed/approved management scope. Discovery never enrolls a resource. Enrollment never grants write authority; the authorization field is structurally fixed to `grants_write: false`.
- Preservation references point to the #1126 Checkpoint Engine. They do not store checkpoint bytes or implement restore. Restore remains a separately authorized operation.
- Reconciliation results compare declared intent and observations. Coverage must be complete before a result may claim convergence; this validator rejects incomplete convergence. Every result asserts `mutations_performed: false`.
- Consolidation plans are deterministic dry-run descriptions. Source-to-result mappings retain provenance; conflicts remain visible for review. No Git merge, ref update, mirror write, or repository mutation is performed.

## Resource identity

Every resource identity names its provider and instance as well as namespace, project and stable provider identifier. A project path alone is not treated as a globally unique identity.

## Contract version

All four record types use `schema_version: 1` and the shared JSON Schema at `schema/fsa-lifecycle-contracts.schema.json`. Unknown fields are rejected. Breaking changes require a new schema version or an explicitly compatible schema revision.

## Validation

Run:

```sh
python3 scripts/validate-lifecycle-contracts.py tests/fixtures/lifecycle
python3 -m pytest -q tests/test_lifecycle_contracts.py
```

The validator uses only the Python standard library. It checks contract-specific safety invariants in addition to structural fields. The JSON Schema is the interchange contract; consumers that need full JSON Schema validation should use a Draft 2020-12 implementation and enable format checking.

## Non-goals

This Phase 1 package does not enroll live repositories, call GitHub/GitLab APIs, write provider state, authorize operations, dispatch workflows, read/write checkpoints, or execute consolidation. Provider integration remains read-only and separately scoped.
