# Vendor operation and evidence runtime engines

This implementation is an offline evaluator for captured evidence envelopes. It is
not a live provider integration and does not perform synchronization.

## Engines

- **Operation ID** — UUIDv5 IDs are stable for a namespace/kind/idempotency-key
  tuple; operations without an idempotency key receive a fresh UUIDv4. Reuse
  correlates requests but does not prove duplicate execution.
- **Warning signal** — emits review signals for non-terminal operations,
  incomplete observations, unverified evidence, and stale observations.
- **Conclusive proof** — supports a deliberately small set of explicit claims.
  Unsupported claims and missing prerequisites return `inconclusive`.
- **Distinction** — records explicit semantic rules, including attempted vs
  completed, warning vs proof, provider identity vs authority, and observation
  vs verification.
- **Adapter** — the current adapter boundary normalizes captured provider
  records, redacts secret-like fields before hashing, and validates declared
  capabilities. It is not a network collector.

## CLI

```sh
python scripts/vendor_evidence.py captured-envelope.json \
  --claim operation_completed --output evidence-report.json
```

The input must include an operation, observation, evidence array, and exactly
`{"network_accessed": false, "mutation_enabled": false}` as execution metadata.
The output retains the input and adds warning signals, a proof evaluation, and
distinction records. The schema is
`schema/vendor-evidence.schema.json`.

## Proof policy

`operation_completed` is proven only when the operation state is completed,
the observation is complete, pagination is complete, and every supplied evidence
item is verified (with at least one evidence item). A failed/cancelled state
disproves this claim; all other gaps remain inconclusive.

`no_provider_mutation` is proven only from explicit non-network and
non-mutation execution metadata. This is a statement about the declared local
execution envelope, not independent proof of remote provider state.

Warnings never upgrade a proof result. A repeated operation ID or idempotency
key is a correlation signal, not proof of an echo loop. No authority selection,
conflict resolution, provider writes, or live collection is implemented.

## Adapter boundary and next phase

A future provider collector must be a separately reviewed implementation with
provider-specific read-only permissions, pagination-completeness evidence,
freshness metadata, secret redaction, and contract tests. Capability claims
must be explicit and fail closed. GitHub/GitLab API collection is intentionally
not enabled by this module.
