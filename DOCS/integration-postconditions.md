# Integration postconditions capability

## Purpose and ownership

This contract supplies a small, provider-neutral way to evaluate whether declared integration postconditions hold for the exact target and component revisions in an immutable plan. It is a composed capability, not a new scheduler, dispatcher, mutation engine, authorization authority, evidence journal, registry, or provider adapter.

| Responsibility | Canonical owner | This capability's role |
|---|---|---|
| Integration dependency graph, sequencing and readiness | #1049 | Supplies required postconditions and consumes results |
| Overall discover/plan/authorize/execute/verify/reconcile lifecycle | #962 | Composes the evaluation into the lifecycle |
| Protected-operation enforcement and independent verification policy | #1326 | Owns enforcement coverage and verification requirements |
| Mutation plan, correlation, idempotency and verification coordination | #1240 | Supplies immutable operation/plan identity and write lifecycle |
| Global authorization | #1011 | Sole authorization authority; evaluator cannot authorize |
| Canonical engine/capability registry | #1168 | Decides registration/classification; this proposal remains pending |
| Workflow/API bindings | #1175 | Owns real invocation and management bindings |
| Cross-registry interoperability | #1533 | Not in scope; no registry reconciliation here |
| Remaining blockers to end-to-end operation | #1554 | Consumes evidence and reports unresolved blockers |

## Contract

The versioned envelope is defined in schema/integration-postconditions.schema.json. A plan pins provider and instance, exact target identity, operation ID, immutable plan digest, and a non-empty map of component revisions. Each required postcondition has a stable ID and expected state. Each observation repeats the plan identity and revision map, and includes a timestamp, complete coverage and pagination flags, collector identity/version, explicit read-only/independent declarations, and a stable evidence ID plus SHA-256 digest.

The evaluator in scripts/integration_postconditions.py is offline and deterministic for a supplied clock and freshness window. It does not collect evidence, authenticate collectors, or prove that a collector's independence declaration is truthful; those remain responsibilities of accepted adapters and #1326. It rejects mismatched target/operation/plan/revision evidence, duplicate observations, incomplete coverage, stale timestamps, writer-reported-only observations, missing evidence identity/digests, and unmet expected states.

## Outcome semantics

- verified: every required postcondition has one fresh, complete, exact-identity observation from a declared independent read-only collector and matches its expected state.
- failed: a valid observation contradicts an expected state.
- partial: at least one required observation is incomplete.
- ambiguous: identity/revision mismatch, duplicate observations, or materially future timestamps.
- stale: evidence exceeds the configured freshness window.
- inaccessible / unsupported: the collector explicitly reports that limitation.
- unverifiable: required evidence, provenance, timestamp, collector declarations, or structure is missing/invalid.
- not_applicable: reserved in the shared vocabulary; this initial evaluator does not infer applicability or emit it. A future owner-approved applicability rule must be versioned, owned, and justified before this can be accepted.

No missing, skipped, partial, stale, mismatched, contradictory, or unauthenticated evidence can yield verified. A digest is an integrity reference, not proof of origin or authenticity. Collector declarations are inputs, not trust anchors.

## Safety and non-goals

The evaluator has no network or provider SDK dependency and cannot perform writes, dispatch workflows, authorize operations, retry, remediate, compensate, activate, merge, deploy, publish, or propagate mirrors. It consumes captured envelopes only. Real read-only collectors, collector authentication, evidence persistence, and workflow/API invocation require their existing owners and separate review. Any mutation remains at the owning writer boundary under #1011.

## Offline tests

tests/test_integration_postconditions.py covers exact success, wrong target, wrong component revision, stale evidence, incomplete pagination, writer-reported-only evidence, missing digest, missing observation, mismatched state, duplicate observations, and unsupported schema version. These are contract/evaluator tests, not live provider acceptance or proof of operational integration.
