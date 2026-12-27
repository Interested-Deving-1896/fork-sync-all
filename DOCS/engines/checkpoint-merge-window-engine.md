# Agnostic Checkpoint & Milestone Merge Window Engine

**Issue:** #1661  
**Status:** offline/read-only implementation; pending/unregistered and unbound  
**Version:** 0.1.0

## Purpose

Coordinate bounded merge windows using immutable checkpoints and evidence-backed candidate evaluations. This is a deterministic read-model and planning component. It is not a merge executor, queue, scheduler, dispatcher, authorization authority, milestone registry, merge-decision authority, or lifecycle journal.

## Ownership and reuse

| Concern | Existing owner | Integration rule |
|---|---|---|
| Global authorization and deferrals | #1011 | Sole authorization authority; this engine never grants permission. |
| Milestone model and dependencies | #964 | Consume canonical milestone references and evidence. |
| Testable criteria | #1288 | Consume criterion evaluation; do not redefine criteria. |
| Merge-decision/integration evidence | #1290 | Consume decision evidence; do not recreate it. |
| Generic mutation plan/lifecycle | #1240 | No mutation execution or duplicate lifecycle. |
| Workflow dispatch | #1136 | No dispatch calls or workflow binding. |
| Top-level lifecycle | #962 | Compose only as a planning/evidence stage after owner acceptance. |
| Engine registry | #1168 | Pending until registry owner accepts. |
| Workflow binding / Full Pipeline | #1175 | Unbound until binding owner separately accepts. |
| Mirror topology / Git refs | #985 / #987 | Consume exact observations; do not propagate or write refs. |

## Offline interface

Run one operation using JSON on standard input:

    python3 scripts/merge_window_engine.py < request.json

Supported operations:
- capture_checkpoint: validate a complete source snapshot and calculate a stable SHA-256 digest.
- plan_window: evaluate candidates from caller-supplied evidence, apply admission cutoff and capacity, and produce deterministic dependency order and plan digest.
- transition_window: validate one state transition without persisting or executing it.
- reconcile_window: classify supplied post-window observations; a merge is reported as verified only when independent verification and resulting ref identity are present.

The implementation uses only the Python standard library. It performs no network calls, subprocess execution, provider access, repository writes, merge operations, queue operations, or workflow dispatches.

## Evidence and determinism

Every window must reference one or more canonical milestone IDs with exact milestone and testable-criteria revisions owned by #964/#1288, and must declare start, end, and stop conditions. Every candidate is bound to provider/repository/change identity, exact head and base SHAs, target ref, admission time, observation time, evidence revision, milestone-evidence revision, checks, review, mergeability, dependency and policy status. The candidate evidence digest binds the complete supplied candidate observation. Evidence older than the configured maximum age, future-dated evidence, missing fields, unknown dependencies, dependency cycles, cutoff violations, and failed prerequisites fail closed.

Plan digests cover the canonical serialized plan fields, including each complete candidate evidence digest and exact milestone references. Re-evaluation with the same input produces the same result. Any change to a candidate SHA, base SHA, target ref, evidence revision, policy version, checkpoint digest, cutoff, or capacity changes the plan input and invalidates the prior evaluation.

Eligibility is advisory only. A separate, independently authorized writer must revalidate all mutable conditions at its own boundary. A plan or green CI result never grants merge permission.

## Lifecycle and reconciliation

The lifecycle transition validator rejects invalid state changes and requires a reason for blocked, cancelled, or reconciliation-required transitions. It does not store events or create a journal.

Reconciliation consumes a post-window checkpoint and independent observations. It distinguishes verified merged/not-merged outcomes, partial application, external change, verified failure, ambiguity, and unverifiability. Missing or ambiguous observations remain ambiguous. A window closure does not imply milestone completion; milestone criteria remain owned by #964/#1288 and must be independently recomputed from authoritative evidence.

## Schemas and fixtures

- schema/merge-window-checkpoint.schema.json
- schema/merge-window-plan.schema.json
- schema/merge-window-eligibility.schema.json
- schema/merge-window-lifecycle-event.schema.json
- schema/merge-window-reconciliation.schema.json
- config/merge-window-engine.example.json

## Validation

    python3 -m unittest discover -s tests -p 'test_merge_window_engine.py'
    python3 -m unittest discover -s tests -p 'test_merge_strategy_classifier.py'

JSON Schema files target Draft 2020-12. The example fixture is a deterministic, synthetic, offline input; its checkpoint digest is illustrative, not a captured repository observation.

## Explicit non-capabilities

No merges, auto-merge, merge-queue admission, live provider writes, workflow dispatch/reruns, mirror propagation, registry edits/activation, workflow binding, settings/credentials/protection changes, releases, deployments, production activation, or live acceptance. The scheduled auto-merge-prs workflow is not called, enabled, or changed.

Independent review is required before any integration. #1168 and #1175 retain their respective registration and binding decisions.
