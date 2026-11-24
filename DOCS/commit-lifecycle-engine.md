# Commit Lifecycle Engine (read-only foundation)

The Commit Lifecycle Engine (short name: Commit Engine) provides a provider-neutral vocabulary for commit identity, provenance, CI evidence, and lifecycle decisions. This first slice is a deterministic offline observer; it makes no provider API calls and performs no repository mutations.

## Contract

The schema at schema/commit-lifecycle-observation.schema.json defines version 1.0. Each observation is bound to one full 40-character commit SHA and carries provider/repository identity, check-run evidence, legacy commit-status evidence (one latest record per context), collection completeness, and errors.

Repository identity is provider-qualified. GitHub uses owner/repository; GitLab may use nested namespace paths such as group/subgroup/project. Path segments must be non-empty and may not be "." or "..".

Collectors must paginate every provider endpoint, resolve the latest status per legacy context, preserve source URLs, and set collection_complete=false on any API, parsing, pagination, or authorization failure. An empty result is not evidence of success.

## Classification

- success: complete, error-free evidence exists and every reported context is successful.
- failure: at least one failure/error is reported and collection is complete.
- pending: at least one queued/in-progress context; no failure.
- attention_required: neutral, skipped, cancelled, timed-out, or action-required evidence.
- unknown: an unrecognized provider state was returned.
- no_status: collection completed but no status evidence exists.
- incomplete: missing/invalid fields, API errors, incomplete pagination, or SHA mismatch.

Only success sets is_verified_success=true. Incomplete collection always takes priority because unseen evidence may change the result. Failure takes priority over pending when collection is complete.

## Run an end-to-end read-only observation

The provider adapters can be invoked directly, or through the orchestration entry point, which collects evidence and immediately applies the shared classification contract:

    python3 -m scripts.observe_commit_lifecycle --provider github --repository owner/name --commit-sha FULL_40_CHARACTER_SHA
    python3 -m scripts.observe_commit_lifecycle --provider gitlab --repository group/subgroup/project --commit-sha FULL_40_CHARACTER_SHA

The GitLab command accepts `--api-root` for self-managed instances. Tokens are read from `GITHUB_TOKEN`/`GH_TOKEN` or `GITLAB_TOKEN`/`GITLAB_ACCESS_TOKEN`. The command emits both the raw observation and normalized result. It returns 0 only for verified success; every other classification returns 2. It performs provider GET requests only and never mutates a repository.

To aggregate a previously captured observation without network access:

    python3 scripts/commit_lifecycle_engine.py --input observation.json --expected-sha FULL_40_CHARACTER_SHA
    python3 -m unittest tests.test_commit_lifecycle_engine tests.test_commit_lifecycle_orchestration -v

Exit code is 0 only for verified success; all other classifications return 2. No network access is performed.

## CI consumer integration

`scripts/check-ci.sh` consumes the provider-neutral observation command for GitHub and GitLab. The legacy `check-osp-ci.sh` and `check-ooc-ci.sh` entry points delegate to this shared consumer so their status semantics cannot drift.

The output contains only repositories that are not verified success. `scripts/check-osp-ci-summary.sh --count` counts all non-green or unverified entries; `--failure-count` and `--repos` select actionable failures only. The workflow may dispatch the resolver for actual failures, but never for pending, no-status, unknown, or incomplete observations. Scope-level conditions such as quota exhaustion, empty enumeration, unmatched filters, and budget exhaustion produce explicit incomplete records rather than an empty array.

## Integration boundaries

- Execution Boundary Engine remains the single authorization gate for any future mutation.
- Verification Engine validates implementation and test evidence; it does not redefine commit status.
- Production-Ready Engine decides release readiness using this engine plus broader operational criteria.
- Fleet Engine aggregates per-repository/runner observations; it must not convert missing evidence into green.
- Workflow, branch-update, commit-writing, and mirror engines may consume this read-only result, but this foundation grants them no write permission.

## Deferred work

Additional provider collectors, cross-provider contract tests, exact-SHA revalidation at collection time, signatures/provenance, workflow integration, dashboards, and guarded commit-writing operations are separate stages. Live dispatches, pushes, merges, deployments, secrets/settings changes, and downstream mirror writes are out of scope for this PR.
