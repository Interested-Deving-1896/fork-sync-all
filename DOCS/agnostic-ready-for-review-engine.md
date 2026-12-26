# Agnostic Ready-for-Review Engine

## Purpose

The Agnostic Ready-for-Review Engine (ARRE) evaluates whether an open draft pull request or merge request has enough current, exact-head evidence to be presented to reviewers. It is provider-neutral at the contract/evaluator layer and is designed for GitHub and GitLab adapters.

ARRE answers **“is this draft ready to be reviewed?”** It does not answer “is this safe to merge?” The separate Agnostic Ready-to-Merge Engine (ARTM) owns merge-readiness assessment.

## Initial implementation

- Contract: `schemas/agnostic-ready-for-review.schema.json`
- Offline evaluator: `scripts/agnostic-ready-for-review.py`
- Tests: `tests/test_agnostic_ready_for_review.py`

Run:

```sh
python3 -m unittest discover -s tests -p 'test_agnostic_ready_for_review.py' -v
python3 scripts/agnostic-ready-for-review.py evidence.json --output report.json
```

## Evidence and verdicts

Evidence is bound to the exact base and head SHA and includes current draft/open state, diff availability, linked work item or explicit rationale, description completeness, scope review, test evidence, required check states, and blocking findings.

- `ready_for_review`: all supplied readiness requirements pass.
- `not_ready`: a blocking requirement or finding exists.
- `waiting`: a required check is pending, cancelled, skipped, or neutral.
- `excluded`: reserved for a future provider adapter to classify non-candidate objects.

Missing, malformed, stale, or contradictory evidence fails closed. A skipped required check is not a pass.

## Execution boundary

The initial slice is offline and report-only. A ready verdict emits a recommended `mark_ready_for_review` action but always sets `execution_enabled: false`.

A future provider executor may transition a draft PR/MR only after:
1. Re-fetching the current provider object and verifying its exact head SHA and draft state.
2. Revalidating all evidence freshness and required gates.
3. Obtaining a separate operation-bound #1011 authorization explicitly scoped to the provider, repository, change ID, exact head SHA, and draft-to-ready transition.
4. Recording an auditable before/after result and refusing retries when the object has changed.

The engine must never submit an approval, request or impersonate an independent review, alter branch protection, merge, enable auto-merge, enter a merge queue, close a change, deploy, release, rotate credentials, or propagate mirrors. Marking ready does not imply reviewer assignment; reviewer coordination is a separate capability and authorization.

## Composition

ARRE composes the existing PR/MR intake and evidence gates, reviewer evidence engine, independent-review evidence engine, and ARTM without duplicating their authority. It does not create a second engine registry or workflow dispatcher. Registration and activation remain governed by #1168, #1175, and #1011.

## Current limitations

There is no live GitHub/GitLab evidence collector or state-transition executor in this tranche. The caller must supply normalized evidence. The evaluator does not authenticate that evidence or independently inspect a diff. Provider adapters, shadow-mode validation, exact-head rechecks, and an authorization-enforcing executor are future work and must be separately reviewed before activation.
