# CI Required Engine contract

Status: provider-neutral evaluator hardened for explicit policy/evidence completeness; live GitHub/GitLab adapters and production wiring remain pending.

## Authority and inputs

The engine is a read-only evaluator. Its caller supplies the exact target repository and expected commit SHA, the versioned required-check policy, provider records tied to a commit SHA, and retrieval metadata. It does not discover policy or call provider APIs itself.

An empty or unavailable policy is inconclusive, not a pass. Missing, skipped, cancelled, stale, duplicate, or untrusted evidence is never silently promoted to success.

## Completeness contract

Callers must explicitly report:

- policy_available: true only when required-check policy was successfully read and authenticated;
- evidence_complete: false if any required endpoint/page could not be retrieved or parsed;
- pagination_complete: true only when the provider adapter has established that all pages were consumed;
- retrieval_errors: sanitized diagnostic strings, with tokens and sensitive headers excluded.

Any unavailable policy, incomplete evidence, or unproven pagination blocks a green result. A directly observed required-check failure remains a failure even when other retrieval is incomplete. A green result is impossible unless the policy and all evidence are explicitly complete.

## Current implementation

scripts/ci-required-engine.py is a pure provider-neutral evaluator. It performs no network access and has no credentials or mutation capabilities. tests/test_ci_required_engine.py covers exact-SHA success, stale/missing/skipped/unknown checks, failure versus pending, duplicate evidence, empty/unavailable policy, partial retrieval, pagination uncertainty, and observed failures during partial retrieval.

## Remaining integration work

1. Extend the existing shared scripts/includes/platform-adapter.sh transport with structured HTTP metadata and failure-aware pagination; do not add another credential store or HTTP client.
2. Add read-only GitHub and GitLab policy/evidence collectors on that shared transport.
3. Normalize check runs, legacy statuses, GitLab pipelines/jobs and statuses while preserving exact repository/ref/SHA and provider-native context.
4. Feed explicit completeness and retrieval errors into this evaluator; unavailable branch protection/ruleset policy must remain inconclusive.
5. Connect the evaluator to the existing CI target registry and read-only Dashboard/CLI surfaces.
6. Add sanitized provider fixtures, run focused tests and repository validators, and register only through the canonical engine manifest owner.

This engine does not replace check-ci.sh, resolve-ci.sh, the PR quota gate, or any test runner. It does not dispatch, rerun, merge, deploy, or authorize a merge. A passing result is not proof of code quality, security, regression coverage, or milestone completion.
