# Operational Event Contract

Monitoring & Observability produces operational evidence. Dashboard is a read-only
consumer of normalized events and derived read models, not a second source of truth.

## Contract

The versioned JSON Schema is `schema/operational-event.schema.json`. Events carry
provider-neutral source identity, optional repository/workflow/runner/connectivity/
incident/ad-hoc context, timestamps, status, severity, freshness, completeness,
collection errors, and evidence references.

Unknown, stale, partial, and unavailable are explicit states. A collector that
cannot reach a provider must report unknown/unavailable with a collection error;
it must never emit healthy/online as a fallback. Evidence references identify API
records, workflow runs, logs, artifacts, or local records. Credentials, tokens,
passwords, and secret values are prohibited.

## Ownership and flow

- Monitoring & Observability owns collection, normalization, provenance, and event quality.
- Connectivity & Availability owns provider reachability and online/offline/degraded state.
- Incident Detection correlates events and creates signals; it does not rewrite source observations.
- Dashboard consumes the read model and displays freshness/completeness alongside status. It is not an executor.
- Ad-Hoc Operations accepts typed requests. Inspect/plan/execute mode is explicit; mutation authorization references an independently approved record, never prompt text.

## Safety boundaries

1. Monitoring and Dashboard integrations are read-only by default.
2. Existing telemetry and runner-status collectors are candidate adapters, not permission to dispatch workflows or mutate repositories. Quota-monitor's dispatch-capable behavior remains outside passive collection.
3. Offline mode may inspect local cached data and prepare plans. It must show cache age and provenance; it must not silently queue or replay mutations on reconnect.
4. Reconnection triggers reconciliation and fresh precondition checks, not blind replay.
5. Ad-Hoc requests resolve to a registered operation type and owning domain engine. Free-form text is input, not executable shell/code and not authorization.
6. Every execution path requires a reviewable plan, explicit authorization, precondition checks, postcondition verification, and an audit record.

## Existing collector integration

`scripts/pipeline-telemetry.sh` emits a per-run trace artifact.
`scripts/operational_event_adapter.py` converts that artifact deterministically into
JSONL `workflow.run`, `workflow.job`, and `workflow.step` events. Supply
`--repository owner/name`; freshness is derived from `generated_at`, missing
timestamps remain unknown, empty job collections remain unknown, and a full
100-job page is marked partial rather than assumed complete.

`scripts/runner-status.sh` now marks quota skips and unavailable API probes unknown.
Pagination/API or JSON failures also mark the resulting snapshot partial/unknown.
Set `RUNNER_STATUS_JSON=/path/to/runner-status.json` to write a sanitized,
machine-readable snapshot. It includes counts, workflow queue groups, bounded
run metadata, quota remaining, collection quality, and redacted/truncated error
summaries. Quota skips and unavailable probes also write an explicit
unavailable/unknown snapshot. Pass the snapshot to
`scripts/operational_event_adapter.py --input ... --repository owner/name`; the
adapter detects runner snapshots and emits `runner.capacity` and `runner.queue`
events. Partial/unavailable snapshots remain unknown and retain provenance. Do not adapt
`scripts/quota-monitor.sh` as passive telemetry without separating its
workflow-dispatch behavior.

## Delivery sequence

1. Land and validate this schema contract.
2. Add deterministic adapters for pipeline telemetry and runner status (pipeline trace adapter implemented; runner JSON/partial-pagination work remains).
3. Publish a read-only operational event artifact/API.
4. Connect Dashboard to the read model with freshness and evidence.
5. Add Connectivity & Availability aggregation and offline reconciliation.
6. Add typed Ad-Hoc request schema, authorization gate, and domain-engine routing.
7. Add end-to-end tests proving denied/unknown/offline cases fail closed before any live execution.
