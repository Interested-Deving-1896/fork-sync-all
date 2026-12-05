# Merged/Committed-to-Docs Trigger Planner

`scripts/docs_trigger.py` is a fail-closed offline eligibility evaluator. It consumes normalized evidence from existing committed/merged reporting, status-check, live-repository and workflow owners. It does not query providers, dispatch workflows, create branches or pull requests, or write documentation.

## Ownership

- `config/docs-trigger-policy.json` is the reviewed source-repository, ref, documentation-profile and target-ownership allowlist.
- `schema/docs-trigger-evidence.schema.json` describes the normalized evidence envelope.
- #1156 owns exact-revision required-check completeness and terminal state.
- #1255 owns verified committed and merged reports.
- #1136 owns dispatch mechanics and policy integration.
- #1268 owns documentation auditing, planning, generation, validation and reviewable changes.
- #1011 remains the global authorization and mutation boundary.

The planner returns `plan_only` and `not_dispatched`. Eligibility is not proof that documentation was refreshed, committed, merged or propagated.

## Fail-closed requirements

The resulting target-side revision must match the commit/merge report and required-check inventory. The inventory must be complete and requiredness known; at least one required check must exist, and every required check must be successful on that exact revision. Missing, skipped, neutral, pending, failed, stale, inaccessible or mismatched evidence blocks the plan. Source repositories, target refs, profiles and documentation targets must be explicitly allowlisted. Delegated targets are excluded.

## Local use

```sh
python3 scripts/docs_trigger.py --evidence evidence.json
python3 -m unittest discover -s tests -p 'test_docs_trigger.py' -v
```

Evidence must come from trusted, revision-pinned outputs of the owning engines. Never construct successful evidence from a local checkout, open/approved PR, dispatch response or partial check scan.

## Activation status

This is a plan-only component and is not wired to a live workflow trigger. Live dispatch, documentation writes, downstream changes and default-branch updates require separate exact-scope authorization and integration review.
