# Offline workflow review and compute lifecycle (proposal)

This implementation slice supplies deterministic, offline contracts for the proposed
capabilities in [#1572](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1572)
and [#1573](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1573).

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
- Incomplete workflow graph coverage produces `unknown`, never a clean verdict.
- A review verdict or compute plan is not authorization and cannot execute work.
- SHA-256 over canonical JSON is used for content identities.
- Resource choice is deterministic (lexicographically smallest compatible resource ID).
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
