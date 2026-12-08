# Bottleneck Engine provider collectors

## Status and contract

The new scripts/bottleneck_provider_collectors.py is the first read-only GitHub/GitLab collection slice for FSA issue #1292. It emits a provider-neutral **collection envelope**, not a ranked bottleneck report. The offline analyzer in scripts/bottleneck_engine.py remains unchanged and does not yet consume this envelope.

The collector currently captures:
- GitHub Actions workflow-run records for one owner/repository scope.
- GitLab pipeline records and their child job records for one project ID or URL-encoded project path.

Each retained record is projected onto an allowlisted set of identity, state, timestamp and source-reference fields. Provider response bodies and arbitrary payloads are not copied into the report. Secret-like keys are recursively redacted before retained data is emitted.

## Invocation

    GITHUB_TOKEN=... python3 scripts/bottleneck_provider_collectors.py \
      --provider github --scope Interested-Deving-1896/fork-sync-all \
      --since 2026-12-01T00:00:00Z --until 2026-12-08T00:00:00Z

    GITLAB_TOKEN=... python3 scripts/bottleneck_provider_collectors.py \
      --provider gitlab --scope openos-project/ops/fork-sync-all \
      --since 2026-12-01T00:00:00Z --until 2026-12-08T00:00:00Z

Tokens are read only from environment variables (GITHUB_TOKEN/GH_TOKEN or GITLAB_TOKEN). The client issues GET requests only. No token is written to a file or report. A public GitHub repository can be queried without a token, subject to unauthenticated API limits.

## Completeness and safety

- Pages are fetched sequentially and follow GitHub Link or GitLab X-Next-Page pagination.
- Pagination links must preserve the exact origin and endpoint path. Cross-origin or endpoint-changing cursors fail closed.
- Page and record caps are explicit; reaching a cap marks the collection partial.
- GitHub total_count is compared with the number of collected workflow runs.
- GitLab pipeline and per-pipeline job pagination gaps are combined into the same coverage record.
- HTTP errors, malformed responses, repeated cursors, and incomplete child-job collection are surfaced as gaps, never silently treated as zero work.
- Collection timestamps and the requested time window are retained. GitHub's date-level API filter may include records outside the exact requested instants; consumers must apply exact timestamp filtering before measurement.
- This first slice does not collect group-level shared compute quota usage, runner registration/availability, repository PR/MR state, dependencies, or historical baselines. It must not attribute a group quota to an individual project.
- It does not calculate impact scores, infer throughput loss, rank bottlenecks, or make operational recommendations. Those require cross-engine evidence and calibrated measurements.
- No queue cancellation, job retry, workflow dispatch, runner/quotas/settings change, spending, branch/ref mutation, merge, deployment, or mirror propagation is implemented.

## Follow-up

Next slices should add provider-specific runner/quota evidence only where the relevant APIs expose authoritative scope and attribution, then normalize CI failure/rework and work-state/dependency evidence. Historical replay and false-positive calibration must precede a production ranking/recommendation layer. Registry and workflow bindings remain governed by FSA #1168/#1175 and the reviewed capability contract; this collector does not register or activate an engine.
