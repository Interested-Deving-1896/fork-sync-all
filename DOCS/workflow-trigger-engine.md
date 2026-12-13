# Agnostic Workflow Trigger Engine — offline foundation

Tracking issue: #1550. Candidate stable ID: `workflow-trigger` (provisional; #1168 is the sole registry owner).

## Ownership boundary

This is a trigger-source inspection and event-condition evaluation subsystem, not a dispatcher. #1136 remains the sole workflow catalog/dispatch/provider-adapter owner; #1175 owns engine/workflow bindings and Full Pipeline membership; #1011 owns authorization. The generated `docs/workflow-triggers.md` is an inventory artifact, not a canonical normalized contract; its source note says it was generated 2026-11-28. This evaluator consumes supplied normalized snapshots and does not replace that generator or infer live state.

## Contract

`scripts/workflow_trigger.py` evaluates one event against a revision-pinned JSON snapshot. It checks exact provider/repository scope, workflow source revision, supported event/action/ref/path/input conditions, and reports `matched`, `unmatched`, `ambiguous`, `unsupported`, `incomplete`, or `stale`. It emits a deterministic digest and preserves incomplete coverage. Dynamic expressions and provider-specific negative glob semantics are not guessed.

The schema is a snapshot shape, not a YAML parser or complete provider semantics model. This first implementation intentionally uses a conservative subset. Provider-specific expressions, reusable-workflow expansion, schedules/time zones, concurrency, permission analysis, input schemas, and full graph reachability remain gaps.

## Safety

Offline/read-only only. No workflow file writes, trigger activation, scheduling, queue operations, secrets/variables, provider API calls, dispatch, registry activation, workflow binding, or Full Pipeline membership. Dispatch, activation, and provider-write flags are always false.

## Test

Run `python -m pytest -q tests/test_workflow_trigger.py`. Tests cover deterministic matching, stale revisions, dynamic expressions, unsupported negative patterns, exact scope, missing event coverage, ambiguous matches, and provider mismatch.
