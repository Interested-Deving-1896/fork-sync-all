# PR/MR Status Truthfulness & Readiness Reconciliation

This offline-first contract keeps check status, review status, draft lifecycle, mergeability, policy and evidence freshness independent.

## Why green checks can coexist with work in progress

A successful check conclusion describes the checks observed for a particular revision. It does not mean that a draft PR has been marked ready, that reviewers have been requested, that required approvals exist, or that branch protection permits merging. The dimensions can therefore be simultaneously true:

- checks: `passed`
- review: `none_requested`
- lifecycle: `draft`
- mergeability: `blocked_by_draft`
- overall disposition: `draft`

The phrase “All checks have passed” must remain explicitly scoped to check evidence. It must never be promoted to “all PR requirements passed”.

## Contract and evaluator

- Schema: `schemas/pr-mr-status/pr-mr-status-snapshot.schema.json`
- Offline evaluator: `scripts/pr_mr_status_reconcile.py`
- Tests: `tests/test_pr_mr_status_reconcile.py`

The evaluator consumes one normalized snapshot. Evidence must be complete, fresh and bound to the exact head and base SHAs before an affirmative readiness conclusion is possible. The evaluator is read-only and reports `mutations_performed: false`.

## Ownership boundaries

This is a reconciliation/presentation layer, not a check collector, review collector, provider adapter, merge executor, reviewer requester, or authorization authority. Integrate with #1156 for check evidence and #1631 for PR/MR readiness dimensions; #1542 remains the guarded merge-eligibility owner. #1011 remains the sole authorization authority, #1168 the sole engine registry and #1175 the sole workflow-binding authority.

## Limitations

The first implementation is a deterministic offline foundation. It does not query GitHub/GitLab, infer policy from missing data, request reviews, change draft state, update branches, merge, or claim live provider readiness. Provider adapters and registry/workflow integration require their own validated contracts and gates.
