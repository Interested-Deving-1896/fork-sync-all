# Integration postconditions capability

## Purpose and ownership

This is an integration-specific evidence adapter over the canonical provider-neutral Postflight evaluator in #1059/#1060. It is not a second postflight engine, scheduler, dispatcher, mutation engine, authorization authority, evidence journal, registry, or provider adapter.

| Responsibility | Canonical owner | Adapter role |
|---|---|---|
| Integration dependency graph, sequencing and readiness | #1049 | Supplies required postconditions and consumes results |
| Overall discover/plan/authorize/execute/verify/reconcile lifecycle | #962 | Composes the canonical Postflight result |
| Canonical provider-neutral Preflight/Postflight evaluator | #1059/#1060 | Performs acceptance-criteria evaluation |
| Integration-specific provider/instance/target/component identity checks | This adapter | Validates exact identity before delegation |
| Protected-operation enforcement and independent verification policy | #1326 | Owns trust and writer-boundary requirements |
| Mutation plan, correlation, idempotency and verification coordination | #1240 | Supplies immutable operation/plan identity and write lifecycle |
| Global authorization | #1011 | Sole authorization authority; adapter cannot authorize |
| Canonical engine/capability registry | #1168 | Decides registration/classification; this proposal remains pending |
| Workflow/API bindings | #1175 | Owns real invocation and management bindings |
| Remaining blockers to end-to-end operation | #1554 | Consumes evidence and reports unresolved blockers |

## Contract and composition

The versioned integration envelope is defined in `schema/integration-postconditions.schema.json`. It binds provider, instance, exact target, operation ID, immutable plan digest, every component revision, the correlated #1060 preflight result, and the declared execution status. Each required postcondition has a stable ID and expected state. Each observation repeats the plan identity and revision map, and includes a timestamp, complete coverage/pagination, collector identity/version, explicit read-only/independent declarations, and a stable evidence ID plus SHA-256 digest.

`scripts/integration_postconditions.py` performs only integration-specific validation: exact identity matching, freshness, coverage, collector declaration, and evidence-reference checks. It normalizes valid observations into #1060's shared operation/evidence contract and delegates final acceptance-criteria evaluation to `operation_lifecycle.evaluate_postflight`. It does not implement a second postflight decision engine.

The component revision map is normalized to a deterministic SHA-256 revision identity for the canonical lifecycle contract. The provider/instance/target tuple is encoded as a canonical target identity. These mappings are explicit and deterministic; the original values remain in the integration envelope and each observation.

## Outcome semantics

- `verified`: every required postcondition has one fresh, complete, exact-identity observation from a declared independent read-only collector and matches its expected state, and the canonical Postflight evaluator passes.
- `failed`: a valid observation contradicts an expected state, or the correlated execution is explicitly failed.
- `partial`: required observation coverage/pagination or the correlated execution is partial.
- `ambiguous`: identity/revision mismatch, duplicate observations, materially future timestamps, or ambiguous/unknown execution. A later successful read-back does not erase execution ambiguity.
- `stale`: evidence exceeds the configured freshness window.
- `inaccessible` / `unsupported`: the collector explicitly reports that limitation.
- `unverifiable`: required evidence, preflight correlation, provenance, timestamp, collector declarations, or structure is missing/invalid.
- `not_applicable`: emitted only when the requirement carries a versioned applicability rule with a non-empty rule ID, rule version, owner, and rationale. Applicability is never inferred.

A digest is an integrity reference, not proof of origin or authenticity. Collector declarations are inputs, not trust anchors; #1326 and accepted collectors must establish trust.

## Safety and non-goals

The adapter has no network or provider SDK dependency and cannot perform writes, dispatch workflows, authorize operations, retry, remediate, compensate, activate, merge, deploy, publish, or propagate mirrors. It consumes captured envelopes only. Real read-only collectors, collector authentication, evidence persistence, and workflow/API invocation require their existing owners and separate review. Any mutation remains at the owning writer boundary under #1011.

## Offline tests

The tests cover exact success delegated to canonical Postflight, wrong target/revision, stale evidence, incomplete pagination, writer-reported-only evidence, missing digest, missing observation, mismatched state, duplicate observations, unsupported schema, future timestamps, inaccessible/unsupported providers, governed not-applicable, preflight denial, and preservation of execution ambiguity. These are contract/evaluator tests, not live provider acceptance or proof of operational integration.

## Composition with #1049 sequencing evidence

The envelope may include an optional `sequence_plan` containing the exact output of the #1049 deterministic planner. When supplied, the adapter:

- Requires `schema_version=1.0`, `status=ready_to_validate`, `execution=not_performed`, and `authorization=not_requested`.
- Recomputes the planner's canonical SHA-256 digest and rejects altered or malformed plan content.
- Extracts the exact `id → revision` mapping from every sequence component and requires equality with `plan.component_revisions`; missing, duplicate, extra, or changed components fail closed.
- Does not reinterpret dependency waves, readiness, or contract compatibility. Those remain #1049 responsibilities.
- Uses the bound component revisions as part of the existing target/operation/preflight/observation correlation checks before delegating to #1060.

The field is optional during this additive transition so existing #1557 fixtures and consumers remain schema-compatible. A composed caller should supply it; omission means this adapter has not demonstrated a binding to a #1049 sequence plan. Even a valid `ready_to_validate` sequence plan is neither authorization nor execution evidence. This remains an offline contract; it does not create a live collector or workflow/API binding.

