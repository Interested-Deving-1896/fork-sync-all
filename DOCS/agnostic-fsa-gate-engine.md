# Agnostic FSA Gate Engine

**Status:** implementation slice on feat/agnostic-fsa-gate-engine-offline; pending/unregistered; offline/report-only.

## Purpose

The Agnostic FSA Gate Engine is a parent coordination and deterministic aggregation layer for FSA's existing and future gates. It does not replace domain gates, own their underlying facts, or create a second authorization authority.

## Authority and ownership boundaries

- **#1011** is the sole authorization authority. This engine reports authorization as not evaluated.
- **#1254** is a policy-evaluation capability consumed by #1011, not an independent authority.
- **#1352/#1326** own writer-boundary coverage and enforcement verification.
- **#1168** remains the only canonical engine/capability registry. This branch does not register itself or any gate.
- **#1175** remains the workflow-binding authority. This branch creates no workflow binding.
- **#962/#1240/#1237/#1248/#1272** retain lifecycle, mutation, evidence-provenance, and engineering-assurance ownership.
- Domain owners retain their evaluator logic and evidence sources. The parent preserves their results; it does not reinterpret a child pass as authorization.

## Contract files

- config/gate-engine/gate-descriptor.schema.json — versioned gate metadata and applicability.
- config/gate-engine/gate-result.schema.json — exact-subject, revision-bound evaluation evidence.
- tests/fixtures/agnostic-fsa-gate-engine/gates.json — initial, explicitly pending ownership map. It is a fixture, not the canonical registry.
- engines/agnostic_fsa_gate_engine.py — deterministic evaluator/aggregator.

## Evaluation semantics

The evaluator consumes descriptors and result records supplied by the caller. It never invokes child evaluators or provider APIs.

- Every subject is bound to provider, host, repository, and exact revision.
- Only descriptors with lifecycle `active` may produce a passing gate result; proposed, pending, registered, validating, suspended, deprecated, retired, and unknown lifecycle states remain pending.
- Result contract versions and complete subject objects must match exactly.
- Duplicate IDs, duplicate results, unknown gate IDs, missing dependencies, and dependency cycles are rejected.
- Required missing, malformed, stale, expired, future-dated, mismatched, or unavailable evidence is not a pass.
- Evaluator identity/version is mandatory; result evidence and provenance are preserved in the aggregate.
- Explicit expiry must not precede observation time; expired evidence is stale.
- A required skipped or advisory result blocks readiness.
- not_applicable is derived only from explicit descriptor selectors; a child result cannot self-declare it.
- A dependency that is not pass or explicitly not_applicable blocks a dependent passing result.
- The aggregate status is deterministic and does not confer authorization, approval, merge permission, or execution permission.

## Status precedence

Required-gate outcomes aggregate using this precedence:

fail → blocked → stale → unknown → error → pending → pass.

A result's pass status requires at least one evidence reference. Optional gate failures are preserved in per-gate output but do not satisfy or override required gates.

## Running tests

The module uses only the Python standard library. Run:

    python -m unittest discover -s tests -p 'test_agnostic_fsa_gate_engine.py'

No workflow is added or modified by this slice.

## Explicit limitations

The inventory is an initial, evidence-linked ownership map, not a claim of complete repository-wide gate discovery. It does not scan workflows, infer bindings, execute evaluators, read provider state, or establish complete coverage. Several entries are represented as owner references pending validation against their canonical contracts. The manifest path/schema for #1168 remains unresolved; do not infer or create one here.

## Deferred work

- Complete repository-wide gate discovery and coverage accounting at an exact source revision.
- Owner-reviewed conformance adapters for existing gate evaluators.
- Canonical #1168 registration proposal and #1175 bindings, only after independent review and acceptance.
- Any workflow integration, live provider access, dispatch, approval, merge, activation, or mirror operation.

All deferred work remains outside this authorization addendum.
