# Recommended Continuation Engine

Issue: [#1319](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1319)

## Current implementation slice

This read-only evaluator ranks candidate next steps from an explicitly supplied
work-state snapshot. It distinguishes candidate next steps, evidence-first work,
human-authorization-required work, review-required work, blocked work, and
completed/cancelled work. Ordering is deterministic.

## Boundaries

- The evaluator does not verify the truth or freshness of supplied evidence,
  prerequisites, blockers, or lifecycle state.
- Any non-empty prerequisite list is conservatively blocked; the evaluator
  cannot authenticate prerequisite satisfaction from a caller-controlled snapshot.
- Every protected action is categorized as human-authorization-required,
  regardless of any authorization or approval field in the input. The canonical
  #1011 decision must be checked at the actual protected writer boundary.
- It does not replace #1324 Implementation Sequence, #1153 workstream records,
  or existing project/task registries.
- It does not schedule, dispatch, execute, mutate, merge, deploy, or authorize.
- #1168 remains the sole engine registration authority.

## Run

```sh
python3 scripts/recommended_continuation.py work-state.json --output recommendations.json
pytest -q tests/test_recommended_continuation.py
```
