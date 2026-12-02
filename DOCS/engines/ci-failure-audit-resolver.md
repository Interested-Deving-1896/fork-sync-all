# CI Failure Audit & Resolver Engine

Status: read-only audit implementation; live provider collection and remediation integration are not yet complete. Contract version: 1.0.0.
Tracking issue: https://github.com/Interested-Deving-1896/fork-sync-all/issues/1289

## Purpose

Normalize GitHub Actions and GitLab CI failure evidence into a provider-neutral
record model, classify likely failure domains, correlate repeated incidents,
and preserve evidence provenance and completeness.

## Current implementation boundary

The implementation is deliberately read-only. Pure GitHub Actions and GitLab
pipeline payload adapters map already-fetched run/job objects into the record
contract; the normalizer redacts common credential formats, classifies failure
signatures deterministically, and emits a machine-readable report. Network
clients, pagination, and credential handling are not yet wired. It does not
call provider APIs, rerun pipelines, create or close issues, edit files, commit
patches, or invoke an AI model.

## Input contract

The top-level JSON object contains a records array. Each record identifies a
provider (github, gitlab, or unknown) and project, and may include pipeline/job
identifiers, exact commit SHA, ref, status/conclusion, job/step names, failure
message, bounded log excerpt, source URL, and observation timestamp.

transport_status is available, partial, or unavailable. A failed API request
must be represented as unavailable/partial evidence, never as an empty
successful result. Missing logs and reports remain incomplete. Skipped,
cancelled, neutral, pending, unknown, and missing terminal states are never
treated as passing. Only an explicit provider success state is classified as
not_a_failure; this is not by itself proof that a required check set passed.

## Classification and redaction

Recognized deterministic categories: permissions/secrets, quota/rate limits,
dependency/toolchain, runner/provider, timeout/cancellation, test/source
regression, external dependency, workflow configuration, unknown/mixed, and
evidence collection failure. Classification includes confidence and basis;
these are signals, not definitive root-cause claims.

Redaction covers common GitHub and GitLab tokens, bearer credentials, Slack
tokens, AWS access-key identifiers/secret-key assignments, JWT-like values,
and PEM private-key blocks. Pattern redaction is defense in depth, not a
substitute for provider-side masking or secret-safe log acquisition. Collectors
must avoid persisting raw credentials and must redact before reports/artifacts.

Repeated records are grouped by a stable incident key, but every occurrence is
preserved. Correlation does not delete evidence.

## Security and authorization

- Provider adapters must enforce bounded log size, pagination, and request budgets.
- Never send raw secrets or unredacted logs to an AI model, issue, artifact, or commit.
- This module has no write credentials and no mutation path.
- Remediation proposals must route through Defect Resolver and Patching & Dry-Run,
  with Global Authorization Gate controlling writes.
- Reruns and dispatches remain owned by the workflow execution engine.
- Resolution requires required checks passing on the exact patched commit SHA.
  Skipped, cancelled, neutral, stale, or unavailable checks do not verify a fix.

## Verification

Run:
`python3 -m unittest discover -s tests -p 'test_ci_failure_*.py' -v`

Offline tests cover classification, explicit-success semantics, unknown/missing
terminal states, unavailable and partial evidence, cancellation, repeated
incidents, common token redaction, invalid input, provider payload mapping,
and CLI output.

## Remaining implementation

1. Add read-only GitHub Actions and GitLab pipeline/job/test-report collectors
   with bounded pagination, bounded log excerpts, and explicit transport states.
2. Add provider fixture packs for missing logs, outages, partial pagination,
   retries, flaky tests, and stale SHAs.
3. Route normalized defects into issue #1280 without duplicating ownership.
4. Register the engine and workflow binding through canonical owners #1168/#1175
   only after resolving their exact manifest and binding contracts.
5. Add bounded remediation plans and human review after #1011/#1280 enforce
   authorization and dry-run contracts.

Live provider API collection, registry/workflow binding, and live E2E are not
implemented. Autonomous repair and automated issue resolution remain disabled.
