# PR/MR Status Truthfulness & Readiness Reconciliation

Narrow offline-first reconciliation and explanation layer; not a status collector, dashboard, merge executor or authorization authority.

Checks, review, review requirement, lifecycle, mergeability, policy and evidence freshness remain independent. `checks=passed` describes only check evidence. A draft PR may simultaneously have passing checks, no requested reviewers and draft lifecycle.

`review=none_requested` is the observed review state. `review_requirement=required|not_required|unknown` is a separate policy conclusion. Unknown requirements fail closed. `not_required` requires a non-empty `review_requirement_source` identifying the authoritative ruleset/policy evidence; it must never be inferred from no requested reviewers or a generic policy-satisfied flag.

Evidence must be complete, fresh, tied to exact head/base SHAs, include at least one non-empty source, and carry an ISO-8601 observation time.

A positive result is named `eligibility_candidate`, never `merge_ready`. Output always says `merge_authorized=false` and `mutations_performed=false`. It is only an input to existing guarded owners.

Ownership: #1156 owns check evidence; #1631 owns PR/MR branch-update presentation and readiness dimensions; #1542 owns guarded merge eligibility; #1545 owns end-to-end gap accounting; #1011 remains sole authorization authority; #1168 sole engine registry; #1175 sole workflow-binding authority.

Schema: `schemas/pr-mr-status/pr-mr-status-snapshot.schema.json`; evaluator: `scripts/pr_mr_status_reconcile.py`; tests: `tests/test_pr_mr_status_reconcile.py`.

Provider adapters are outside this offline implementation.
