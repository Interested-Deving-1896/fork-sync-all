# Advanced Work Orchestration: bounded tranche sub-capability

## Ownership

This contract is a bounded sub-capability of **Agnostic Advanced Work Orchestration (#1552)**, not a new top-level engine. #1552 continues to own objective interpretation, work-package decomposition and cross-engine coordination. #962 owns the overall discover/plan/authorize/execute/verify/reconcile lifecycle; #1248/#1237 own shared lifecycle identities and evidence semantics; #1011 remains the sole authorization authority; #1240 owns mutation lifecycle coordination; #1168 owns the sole engine registry; #1175 owns workflow bindings.

The tranche evaluator consumes already-defined work packages. It does not create a task database, scheduler, queue, dependency resolver, evidence journal, dispatcher, registry, or authorization mechanism.

## Contract

A work item has a stable `item_id`, immutable source revision (lowercase SHA-256), scope, explicit dependencies, integer priority and positive cost units. Limits are explicit positive integers for maximum item count and total cost units.

The deterministic algorithm is `fsa-tranche-sequential-topological-pack-v1`:

1. Validate unique identities, revision digests, scopes, costs and dependency references.
2. Reject missing dependencies and cycles.
3. Topologically order work items. Ready items are ordered by descending integer priority, then lexicographic item ID.
4. Pack in that order without exceeding either declared limit. Identical normalized inputs produce identical tranche order and digests.

Qualification requires explicit evidence for each item, matching its exact source revision, a valid SHA-256 evidence digest, an affirmative eligibility result, and an allowed scope. Missing, malformed, stale, or negative evidence blocks qualification. Dependency evidence must also qualify.

A sealed manifest pins exact membership, item revisions, scope, dependencies, costs, algorithm version, limits and plan digest. When a tranche depends on work sealed elsewhere, the manifest also requires exact SHA-256 revision snapshots for every external prerequisite; omission or drift blocks sealing/revalidation. SHA-256 is calculated over canonical UTF-8 JSON (sorted keys, compact separators, no NaN). Any material membership, source revision, limit or plan drift invalidates the seal and requires requalification.

Reconciliation is a projection over caller-supplied events; it does not persist events. Each event carries a stable event ID, item ID, exact source revision, state and non-negative sequence. Duplicate conflicts, stale revisions, unknown items, invalid states and out-of-order evidence remain visible and force a blocked/ambiguous aggregate. Successful siblings never mask failed, blocked, unknown or stale members.

## Safety and non-goals

All functions are pure and offline. No provider adapters or network calls exist in the module. A tranche or a successful qualification is evidence only, never permission.

The sealed manifest explicitly fixes all of the following to false: authorization, dispatch, provider writes, queue mutation, merge, publish, deploy, release, workflow activation, registry activation and mirror propagation. This implementation does not include:
- live dispatch, reruns, queue operations or provider writes;
- branch, ref, issue, PR, review or repository-setting mutations;
- merge, release, deployment or publication;
- credential or token access/rotation;
- engine registration or workflow binding/activation;
- mirror or downstream propagation.

## Validation

Run from the repository root:

```bash
python3 -m unittest discover -s tests -p 'test_advanced_work_orchestration_tranche.py' -v
python3 -m json.tool schema/advanced-work-orchestration-tranche.schema.json >/dev/null
python3 -m json.tool tests/fixtures/advanced-work-orchestration-tranche.json >/dev/null
```

The fixture is illustrative input, not evidence of execution or authorization. This branch is pending independent review and exact-head validation. No hosted workflow was dispatched as part of this work.
