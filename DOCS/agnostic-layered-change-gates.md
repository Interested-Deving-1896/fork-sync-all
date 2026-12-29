# Agnostic Layered Change Gates

## Purpose

The layered gate model separates operational CI capacity from change-request policy, branch/ref integrity, and exact-revision validation evidence. It is an offline-first, provider-neutral evaluator with explicit GitHub PR and GitLab MR identity values. It does not claim that the two providers have identical APIs or event semantics.

## Existing FSA responsibilities found during audit

- `.github/workflows/pr-gate.yml` is the existing required **PR Gate**. Its implementation checks GitHub API quota (minimum 400), then reports healthy/degraded capacity. It does not evaluate source/target branch integrity or exact-head test evidence. It also has comment-write permissions and may post a degraded-system comment.
- `.github/workflows/pr-lifecycle-guard.yml` is a reusable quota preflight for workflows that create/process PRs or MRs. Its optional queue-clear input invokes queue management and has `actions: write`; the new evaluator does not call it.
- `.github/workflows/vouch-check-pr.yml` and `scripts/vouch-check-pr.sh` implement contributor trust policy. The script may comment, label, or close a PR. This engine does not invoke or duplicate those writes; trust evidence remains an upstream policy input to future adapters.
- `DOCS/branch-synchronization-engine.md` and `scripts/branch_sync_engine.py` own read-only branch-refresh planning. This engine only validates source/target identity and revision evidence; it does not plan or perform branch updates.
- `.github/workflows/ci.yaml` has narrow path filters, while `.github/workflows/validate-config.yml` covers broader config/script/test/workflow paths with conditional jobs. A skipped conditional job is not a successful check.
- `.gitlab-ci.yml` includes `merge_request_event` pipeline rules. This establishes an MR pipeline event path, not a complete normalized MR policy or exact-head gate adapter.

## Gate responsibilities

1. **CI Capacity Gate** reports `ready`, `constrained`, `unavailable`, or `unknown`. Ready means validation can be attempted; it is never code correctness.
2. **PR Gate / MR Gate** evaluates provider identity, open/ready state, source and target projects/branches, allowed target branch policy, and optional expected target project. Unsupported providers remain unknown/blocked.
3. **Branch Gate** validates immutable source and target SHAs, ref existence, request identity, comparison consistency, expected base SHA, and observed protection evidence. A changed base is stale.
4. **Head Gate** requires each configured check exactly once, completed successfully, from the expected repository and provider event, bound to the exact head and base SHAs. Missing, skipped, neutral, pending, failed, cancelled, stale, duplicate, mismatched, or unknown evidence is never a pass.

The aggregate returns separate dimension results and `pass`, `block`, or `defer`. Capacity constraints defer validation; request/branch/head failures block it. Evidence freshness is evaluated deterministically against the required top-level `evaluation_time` and policy `max_evidence_age_seconds`. Missing, malformed, timezone-naive, future-dated, or over-age observations are `unknown` or `stale`, never fresh. Capacity, branch, and each required head-check observation are all subject to this bound.

## Offline input and use

The versioned input contract is `schemas/layered-change-gates.schema.json`. Every snapshot supplies an ISO-8601 timezone-aware `evaluation_time`, and policy must set a non-negative `max_evidence_age_seconds`. A complete sample is intentionally not treated as authenticated provider evidence: callers must collect and verify provenance before supplying the snapshot.

```sh
python3 scripts/layered_change_gates.py --input gate-snapshot.json
python3 -m unittest discover -s tests -p 'test_layered_change_gates.py' -v
```

The evaluator reads one local JSON file and emits a deterministic JSON verdict. It performs no network access, checkout, provider API request, comment, label, approval, merge, dispatch, branch update, settings change, secret access, release, deployment, or mirror propagation.

## PR/MR event test coverage

The focused offline regression suite runs on GitHub pull-request and main-branch push events through `.github/workflows/layered-change-gates-tests.yml`, and on GitLab merge-request and main-branch push events through the `layered-change-gates-tests` job in `.gitlab-ci.yml`. Both use the same test file and require no provider token. This confirms shared evaluator behavior only; it does not collect or authenticate live PR/MR evidence.

## Provider adapters and integration gaps

This PR establishes the shared contract and evaluator only. It does **not** implement authenticated GitHub or GitLab collectors. A future adapter must authenticate provider event identity, repository/project IDs, exact source/target refs and SHAs, required-check configuration, workflow/job identity, run ID and attempt, observation time, and trusted result provenance. GitHub and GitLab evidence must retain provider-specific fields rather than pretending their status models are identical.

Do not register a second workflow/engine authority. Canonical registration remains with #1168, bindings with #1175, and workflow catalog/dispatch with #1136 after those owners accept the contract. #1011 remains the sole authorization authority for mutations and protected operations.

## Rollout boundary

This is a read-only, offline foundation. It is not yet an operational PR/MR gate and does not change branch protection or required status checks. It cannot establish current provider state from hand-authored snapshots. Project authorization defers all review requirements for this workstream; that deferral is not an independent review or approval. Accepted canonical contracts remain required before registration or activation.
