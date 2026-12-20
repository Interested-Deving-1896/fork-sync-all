# Offline workflow review and compute lifecycle (proposal)

This implementation slice supplies deterministic, offline contracts for the proposed
capabilities in [#1572](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1572)
and [#1573](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1573).

## Current offline validation scope

The compute planner rejects malformed top-level workload snapshots, malformed inventory entries, non-iterable inventories, and inventories that fail during iteration without attempting provider access; these cases defer rather than raising or implying resource availability. A partially yielded resource inventory is never accepted as a complete placement basis. PR-event workflow inventories that fail during iteration produce an unknown verdict rather than a partial review. Workflow review rejects a non-mapping top-level snapshot as unknown. Unsupported or non-string workload requirement keys also defer the plan instead of being silently ignored. Workflow review also rejects non-string or blank job identifiers and malformed recomputation snapshots without raising. Workflow review now treats jobs without steps or a reusable workflow call, malformed job step collections and non-mapping step entries, malformed job/workflow permission scopes, and environment protection evidence absent from the snapshot as incomplete coverage (`unknown`). Explicit `read-all` permissions are understood; unsupported permission values are not interpreted as read-only. The test file currently contains 50 test methods; execution status must be taken from an exact-head test run, not inferred from the presence of tests. Workflow and job permission declarations accept only documented GitHub permission scope names and `read`/`write`/`none` values; explicit null declarations and unknown scope names produce incomplete coverage (`unknown`).

## Capability mapping

| Proposed capability | Implemented responsibility |
|---|---|
| Agnostic Workflow Reviews | `review_workflow`: normalized workflow snapshot review |
| Agnostic PR-Event Safety | `review_pr_event_paths`: PR-trigger and trust-boundary specialization over the same evaluator |
| Agnostic Compute | `plan_compute`: deterministic offline placement assessment |
| Agnostic Computing | Deliberately not an execution adapter; authorization/execution remain deferred |
| Agnostic Computed | Verification remains a separate evidence-gated contract; no provider receipt is fabricated |
| Agnostic Recompute | `assess_recompute`: input/provenance invalidation assessment |
| Agnostic Recomputing | Deliberately not an execution adapter; recomputation remains deferred |

## Safety and determinism

- Inputs are caller-supplied snapshots. The module performs no network or subprocess calls.
- It does not read secrets, credentials, provider state, or host state.
- Unknown or stale resource capability evidence is never treated as available.
- Incomplete workflow graph coverage produces `unknown`, never a clean verdict. Missing/empty trigger declarations, trigger collections containing non-string or blank entries, empty jobs maps, and empty or malformed PR-event workflow graphs also produce `unknown`.
- Workflow and job permission overrides are both inspected; inherited repository-default permissions, unresolved reusable workflows, dispatch paths and environment protection remain unknown rather than being assumed safe.
- Secret references are located across nested workflow/job/step/action-input configuration without resolving or exposing secret values.
- Source revisions must be immutable 40- or 64-character hexadecimal Git object IDs; branch names and mutable refs are rejected as evidence identities.
- Compute placement checks only the explicitly supported requirement keys: architecture, runtime, provider, region, placement, CPU/GPU/NPU/TPU counts, memory, storage, network, accelerator sets and declared cost ceilings. Any unknown or non-string key fails closed to a deferred plan.
- A deferred compute plan uses empty resource/capability identifiers; a planned result requires a valid SHA-256 capability digest. Unknown or absent capability evidence cannot be represented as a successful plan.
- A review verdict or compute plan is not authorization and cannot execute work.
- SHA-256 over canonical JSON is used for content identities.
- Resource choice is deterministic (lexicographically smallest compatible resource ID).
- Explicit numeric requirements are validated even when zero; booleans and string coercions are rejected. Numeric resource requirements and capacity/cost evidence must be finite; NaN, infinity, negative cost evidence and malformed resource identities cannot produce a plan. Finite arbitrarily large integer values are handled without float-conversion overflow.
- Recompute assessment preserves prior-result identity and never overwrites or launches work.

## Local verification

From the repository root:

```bash
python3 -m unittest tests.test_agnostic_workflow_compute -v
```

No workflow, dispatch, provider, or credential integration is included in this phase.

## Deferred integration

All capabilities remain pending and unregistered. Do not add #1168 records, #1175 bindings,
Full Pipeline membership, dispatch paths, provider adapters, reviewer automation, or live
execution until a separately reviewed authorization and ownership decision permits it.

## Offline branch validation

The feature branch includes `.github/workflows/agnostic-workflow-compute-offline-tests.yml`, a push-only test workflow scoped to this branch. It checks out the trusted feature branch with persisted credentials disabled, runs the standard-library unit tests for workflow review, PR-event path analysis, compute planning, and recompute assessment, and validates the JSON schema syntax. It has read-only repository permissions and no provider, credential, dispatch, or compute-submission adapter.
