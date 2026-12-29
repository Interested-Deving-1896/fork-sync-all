# AVCARF contract and fixture baseline

This branch adds the first machine-readable contract layer for the Agnostic Verified Conflict-Aware Reconciliation Facility (AVCARF), tracked by issue #1794.

## Files

- `schemas/avcarf-request.schema.json`: immutable request envelope, pinned commit IDs, ref snapshots, toolchain, built-in strategy, locked-down configuration, platform, and resource limits.
- `schemas/avcarf-result.schema.json`: fail-closed verdicts, ancestry classification, merge bases, conflict evidence, candidate artifact, verification, and redacted provenance.
- `tests/fixtures/avcarf-qualification-catalog.json`: deterministic qualification scenario inventory and expected terminal outcomes.

## Important limitations

These are contract artifacts, not an executable reconciler or a claim that any fixture has run. The catalog deliberately records `specification_only_not_executed`. No Git object analysis, merge-tree computation, worktree creation, ref mutation, provider adapter, registry entry, or workflow binding is included.

The initial schema pins a single built-in `ort` strategy and rejects untrusted execution features by requiring explicit disabled-state assertions. A future implementation must verify those assertions against the actual isolated process environment; accepting a JSON boolean is not proof that a control was enforced.

A candidate is valid only when all required verification flags are true and no conflicts remain. The schema is a structural contract, not cryptographic proof. Independent verification must recompute object and provenance digests.

## Qualification gate

Do not mark this facility operational until the schema is validated with a standards-compliant JSON Schema 2020-12 validator, fixtures execute in a verified disposable environment, negative tests prove original refs and repository state remain unchanged, and independent review is recorded. Registration and workflow binding remain separately gated by #1168 and #1175; authorization remains governed by #1011.
