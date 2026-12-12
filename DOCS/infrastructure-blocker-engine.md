# Infrastructure Blocker Engine (offline foundation)

The initial implementation is a deterministic, offline evaluator for captured infrastructure observations. It does not contact GitHub, GitLab, Incus, runners, hosts, networks, registries, or services. It does not load credentials or perform repairs.

## Ownership boundaries

- Missing files, packages, tools, and dependencies remain owned by #1103.
- Runner lifecycle, health observation, leases, and capacity mechanisms remain owned by #1015.
- Fleet/workstream blocker records and portfolio coordination remain owned by #1108/#1153.
- End-to-end operation lifecycle remains owned by #962.
- #1011 remains the sole authorization authority.
- Integration readiness and sequencing remain owned by #1049.
- Existing operational event, identity, and evidence contracts (#1208/#1237) should be reused as the adapters mature.

This engine classifies infrastructure-specific observations and produces evidence-backed blocker findings. It must not create a parallel blocker database, runner registry, telemetry bus, scheduler, queue manager, authorization gate, dashboard, or remediation executor.

## Supported initial observation categories

Runner availability/capacity, runtime availability, CPU/memory/disk pressure, storage, network, DNS, TLS, service availability, provider quota/rate limits, artifact registries, clock synchronization, configuration drift, compatibility, and unknown.

Statuses are deliberately distinct:

- `blocked`: fresh, complete evidence explicitly reports a blocking condition.
- `degraded`: fresh, complete evidence explicitly reports degradation.
- `clear`: fresh, complete evidence explicitly reports clear.
- `inconclusive`: stale, partial, invalid-time, or unknown evidence.

An empty or partial observation inventory never establishes health or safe resumption. A clear infrastructure finding is not proof of application success and does not grant authorization.

## CLI

```sh
python scripts/infrastructure_blocker.py config/infrastructure-blocker.example.json \
  --as-of 2026-11-30T12:00:00Z --max-age-seconds 3600
```

Input schema: `schema/infrastructure-blocker-observation.schema.json`. The top-level `inventory_completeness` and `sources_scanned` fields are mandatory. A complete set of individually clear observations cannot produce `safe_to_resume=true` unless the inventory itself is declared complete and at least one source was scanned. Future-dated observations are inconclusive.

Every observation should carry source provenance, exact scope, observation time, completeness, and evidence references. Secret-like field names are rejected recursively. The Python validator rejects unknown fields and enforces the schema's uniqueness constraints for scanned sources and evidence references; an optional `operation_id`, when present, must be a non-empty string. Provider-specific collectors are intentionally not implemented in this offline phase. The first captured-data adapter is `scripts/infrastructure_blocker_adapters.py`; it translates an existing `forge-capacity-observe.py` JSON snapshot into the v1.0 observation schema without making provider calls. Run it with `python scripts/infrastructure_blocker_adapters.py capacity.json --operation-id fsa-op-123 --as-of 2026-11-30T12:00:00Z`. The adapter only classifies high-confidence, complete, fresh snapshots; medium/low confidence, partial repository coverage, unknown capacity, stale timestamps, and future timestamps remain `unknown`/partial. The fake-provider contract tests are in `tests/test_infrastructure_blocker_adapters.py`.

## Safety and next integration steps

- Read-only/offline only; no live probes, provisioning, scaling, restart, deletion, network-policy change, quota increase, package installation, credential mutation, workflow dispatch, deployment, or repository mutation.
- Stale, partial, unsupported, inaccessible, conflicting, or unknown evidence must never become a healthy/cleared result. Contradictory status claims for the same operation/source/category/scope are now explicitly classified as inconclusive.
- A finding includes a stable blocker identity, severity, disposition, evidence references, freshness, and resume condition.
- `safe_to_resume` is only an infrastructure observation summary. The operation must still pass its own requirements, integration-readiness, preflight, authorization, and postcondition checks.
- Next phase: audit existing runner/resource/quota/service observation sources; add read-only adapters that preserve raw evidence and pagination/freshness metadata; integrate typed findings into existing #962 and #1153 reports; add fake-provider end-to-end tests. Do not add a second storage or event system.
