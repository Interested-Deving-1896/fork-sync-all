# CI Required Engine contract

Status: initial evaluator implementation; provider adapters and production wiring remain pending.

## Authority and inputs

The engine is a read-only evaluator. Its caller supplies:

- the exact target repository and expected commit SHA;
- the versioned required-check policy discovered from branch protection, rulesets, or an explicitly configured policy;
- check-run and legacy-status records, each tied to a commit SHA;
- evidence provenance and retrieval errors.

The evaluator must not infer a passing policy from whichever checks happen to be present. An empty or unavailable policy is inconclusive, not a pass. A missing, skipped, cancelled, stale, duplicate, or untrusted required check is never silently promoted to success.

## Initial implementation

`scripts/ci-required-engine.py` provides a pure function that normalizes check-run and legacy-status records and evaluates required names against one expected SHA. It performs no network access and has no credentials or mutation capabilities.

`tests/test_ci_required_engine.py` covers exact-head success, stale evidence, missing/skipped/unknown checks, failure versus pending, duplicate evidence, and empty-policy handling.

## Remaining integration work

1. Add GitHub and GitLab policy/evidence adapters with explicit unavailable/incomplete states.
2. Preserve provider request metadata, retrieval timestamps, exact refs, and pagination completeness.
3. Connect the evaluator to the existing CI target registry and read-only Dashboard/CLI surfaces.
4. Add contract tests using sanitized provider fixtures and run the repository's full validators.
5. Register the engine as pending in the canonical engine manifest only after its actual location and ownership contract are agreed and validated.

This engine does not replace `check-ci.sh`, `resolve-ci.sh`, the PR quota gate, or any test runner. It does not dispatch, rerun, merge, deploy, or authorize a merge. A passing result is not proof of code quality, security, regression coverage, or milestone completion.
