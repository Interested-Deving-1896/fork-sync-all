# Agnostic Main Tree Engine

## Purpose

The Agnostic Main Tree Engine creates deterministic, provider-neutral snapshots of an explicitly identified repository tree. It resolves the repository's actual default branch and pins every observation to an immutable commit SHA and root tree SHA. It inventories Git paths and object metadata, records coverage and ownership evidence, validates snapshots, and compares snapshots without writing to providers.

The engine is a shared structural read model. It is not a second layout engine, submodule manager, vendor registry, mirror engine, or authorization authority.

## Boundaries

- #1498 FSA Layout Reconciliation owns relationship-aware layout conformance and staged normalization proposals.
- #1074 Submodule & Directory Management owns dependency and directory semantics, including .gitmodules versus actual gitlink reconciliation.
- #1011 Global Authorization Gate remains the sole authority for any future mutation.
- Canonical layout, import, mirror, template-consumer, dependency, and repository registries remain the sources of truth.

The Main Tree Engine supplies pinned structural evidence to those capabilities. It must not duplicate their policy or infer ownership from names.

## Snapshot contract (schema 1.1.0)

The versioned contract is in schemas/main-tree-snapshot.schema.json. Each snapshot records provider/repository identity, default branch, exact ref, commit and tree object IDs, observation time, scan coverage, path entries, exclusions, and provenance.

Each path's ownership is represented by a non-empty `ownership.classifications` array. Every classification is an independent record containing:
- `class`: one ownership relationship (for example `fsa_managed` or `fsa_mirrored`);
- `evidence`: non-empty evidence strings supporting that specific relationship;
- `confidence`: relationship-specific confidence (`high`, `medium`, or `low`).

Multiple known classifications may coexist. This explicitly represents overlapping relationships without collapsing them into a single label. Classification records must be unique and sorted by class for deterministic snapshots. The `unknown` classification is exclusive: it must be the sole record, with empty evidence and `unknown` confidence. A known classification cannot be asserted without evidence.

Schema 1.1.0 is a breaking contract change from 1.0.0; old single-class snapshots must be explicitly migrated by their producer, not silently interpreted as multi-class evidence.

Incomplete scans must enumerate unavailable paths and must never be reported as clean. Snapshot consumers must retain the distinction between drift, unknown, and a complete clean comparison.

## Offline implementation

scripts/main-tree.py provides:
- `validate SNAPSHOT.json` — structural and semantic validation of identity, coverage, paths, modes, object IDs, independent ownership classifications, and case-fold collisions.
- `compare LEFT.json RIGHT.json` — deterministic added/removed/changed path reporting, including the full before/after ownership records, with repository-identity and coverage checks.

The implementation uses Python's standard library and performs no network, checkout, provider write, or source execution. The JSON Schema is the machine-readable interchange contract; CI should validate it with a Draft 2020-12-capable validator.

## Initial safety posture

This implementation is snapshot/validation/comparison only. It does not create branches, move files, reconcile live repositories, initialize submodules, fetch or execute source, dispatch workflows, mutate queues, propagate mirrors, or change default branches. Any future staged migration must be delegated to the owning engine and separately authorized under #1011, with immutable plans, expected-old SHA checks, a dedicated branch, PR/MR, independent review, and post-change verification.

## Follow-up integration

Before registration or workflow binding, inspect the current canonical #1168 engine registry and #1175 workflow-binding contracts. Integrate with #1498 and #1074 through shared snapshot evidence rather than competing manifests. Fleet-wide scans remain allowlisted and read-only until coverage, quotas, and authorization are reviewed.
