# CI Required provider evidence normalization

`scripts/ci-required-provider-normalizer.py` is an offline normalization layer
between captured provider API responses and the provider-neutral evaluator in
`scripts/ci-required-engine.py` (introduced by PR #1383).

## Contract

The input capture identifies one exact repository, ref, and expected commit SHA.
The output preserves those coordinates and emits evaluator-compatible `records`,
`required_checks`, `policy_available`, `evidence_complete`,
`pagination_complete`, and sanitized retrieval diagnostics.

### GitHub

- Check runs become `source: check_run` records with `head_sha`, native run ID,
  app ID, status/conclusion, timestamps, and URL.
- Legacy commit statuses become `source: status` records with their own SHA,
  context, state, native ID, creator, timestamps, and target URL.
- Required contexts are extracted from a successfully retrieved branch
  protection `required_status_checks` object (`contexts` and `checks[].context`).
- A missing, inaccessible, or malformed policy is unavailable. Empty policy
  does not become a pass. Repository rulesets still require a separate
  authoritative discovery implementation.

### GitLab

- Pipelines, pipeline jobs, and commit statuses retain native IDs, states,
  timestamps, ref, and SHA where the provider supplies it.
- Pipeline job records inherit the SHA from their containing pipeline.
- Protected-branch metadata is not treated as required-check policy. The
  normalizer deliberately reports `policy_available: false` until an
  authoritative GitLab required-check policy source is implemented.

## Fail-closed behavior

Duplicate contexts are preserved for the evaluator to mark ambiguous. Stale or
missing SHAs are preserved rather than silently rewritten to the expected SHA.
Incomplete collection/pagination is carried as false with diagnostics.
Provider-native statuses are not guessed into a green result.

This module performs no network access, credential loading, provider writes,
workflow dispatches, reruns, branch-protection changes, merges, or deployments.
The shared transport and provider collectors remain responsible for retrieval
and for setting completeness flags truthfully.

## Tests

`tests/test_ci_required_provider_normalizer.py` covers exact-SHA preservation,
GitHub policy extraction and unavailability, duplicate contexts, GitLab
pipeline/job/status normalization, and partial retrieval.
