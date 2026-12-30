# AVCARF contract and fixture baseline

This document records the machine-readable contract layer for the Agnostic Verified Conflict-Aware Reconciliation Facility (AVCARF), tracked by issue #1794.

## Files

- `schemas/avcarf-request.schema.json`: immutable request envelope, pinned commit IDs, ref snapshots, toolchain, built-in strategy, locked-down configuration, platform, and resource limits.
- `schemas/avcarf-result.schema.json`: result envelope, object-format binding, verdict invariants, candidate artifact, verification, and redacted provenance.
- `schemas/avcarf-qualification-catalog.schema.json`: fixture inventory and external qualification-attestation reference.
- `tests/fixtures/avcarf-qualification-catalog.json`: deterministic qualification scenario inventory.

## Contract invariants added

- Result commit, merge-base, conflict object, and candidate-tree IDs must all match the declared SHA-1 or SHA-256 object format.
- `verified_candidate` requires a candidate, no conflicts, a supported candidate classification, and every verification flag true.
- `no_op` requires `up_to_date`, no candidate, no conflicts, and every verification flag true.
- `conflicts_present` requires a divergent classification, at least one conflict, and no candidate.
- Every non-success verdict forbids a candidate.
- Fixture IDs are object keys rather than array fields. JSON object keys are unique by construction, so two entries cannot silently reuse an ID with different content.
- A catalog cannot self-promote to `qualified` using a boolean. Qualification requires an external attestation reference, content digests, signer identity, environment image digest, independent review reference, and explicit successful-run/protected-ref assertions.

## Attestation trust boundary

The JSON Schema only validates the shape of a qualification-attestation reference. It does not authenticate the signer, fetch or verify the attestation, prove that the environment was disposable, or establish that the stated checks actually ran. A trusted verifier must retrieve the immutable attestation, verify its signature and digests against an approved trust policy, confirm the independent review, and reject revoked or stale evidence. Until that verifier exists and passes review, the catalog remains `specification_only_not_executed` or `executed_unqualified`; no schema field alone may activate execution.

## Important limitations

These are contract artifacts, not an executable reconciler or a claim that any fixture has run. No Git object analysis, merge-tree computation, worktree creation, ref mutation, provider adapter, registry entry, or workflow binding is included. Boolean verification fields are claims to be checked against execution evidence, not proof by themselves.

## Qualification gate

Do not mark this facility operational until all schemas validate with a standards-compliant JSON Schema 2020-12 validator; fixture and negative suites execute in a verified disposable environment; tests prove original refs and repository state remain unchanged; provenance and any qualification attestation are independently verified; and independent review is recorded. Registration and workflow binding remain separately gated by #1168 and #1175; authorization remains governed by #1011.
