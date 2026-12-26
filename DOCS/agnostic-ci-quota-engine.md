# Agnostic CI Quota Engine

**Status:** Proposed implementation foundation; read-only/offline scope  
**Tracking:** [FSA #1618](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1618)  
**Related capacity contract:** [FSA #1593](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1593)

## Purpose

The Agnostic CI Quota Engine provides a provider-neutral way to observe and evaluate resource budgets that constrain CI execution. It does not treat “quota” as one scalar. Each observation identifies a resource class, unit, provider scope, accounting window, freshness and evidence source.

The engine supplies read-only capacity evidence to the CI Capacity Gate. It is not a scheduler, dispatcher, queue manager, authorization authority, runner provisioner, billing controller or code-validation gate.

## Resource classes

| Class | Examples | Important distinction |
|---|---|---|
| API request budget | GitHub REST/core, GraphQL points, secondary limits; GitLab API limits | API calls are not CI execution minutes. Preserve bucket and scope. |
| CI execution budget | Included/consumed/remaining build minutes or credits | Preserve provider billing period, unit and account/project/group scope. |
| Runner capacity | Active runner slots, eligible runners, runner availability | Capacity may be shared or only partially observable; record confidence and scope. |
| Concurrency / queue | Concurrent-job ceiling, running jobs, queued jobs, observed wait | Queue pressure is not proof that a provider has exhausted a billable quota. |
| Other documented budgets | Provider-specific credits or limits | Support only documented interfaces; otherwise report unsupported/unknown. |

## Observation contract principles

A normalized observation should retain, where available:

- schema version and observation identity;
- provider and adapter capability/version;
- account, installation, group, project and/or repository scope;
- resource class, provider-native resource/bucket name and unit;
- limit, used and remaining values as independently optional fields;
- accounting-window start/end and reset timestamp;
- observation timestamp, freshness deadline and confidence;
- source/evidence reference and provider-native metadata;
- explicit status and any collection/normalization error.

Unavailable values are unknown/absent, never silently converted to zero, unlimited or healthy. Do not calculate remaining = limit - used unless the provider contract confirms compatible units, scope and accounting window. Do not infer reset times.

## Evaluation model

A request may declare requirements for multiple resource classes. Evaluate each independently and produce an aggregate capacity result:

- **ready** — all required resources have sufficiently fresh evidence and satisfy declared floors;
- **constrained** — evidence is valid but one or more resources are near a configured floor or have limited confidence;
- **unavailable** — an observed resource is exhausted or cannot satisfy the requirement;
- **unknown** — required evidence is missing, unsupported, conflicting or errored;
- **stale** — required evidence exceeds its freshness policy.

The first offline evaluator is implemented at `scripts/ci-quota-evaluate.py`, with its observation envelope at `schemas/ci-quota-observation.schema.json` and synthetic tests/fixtures under `tests/`. It matches requirements by resource class/name, exact scope and unit; it never derives missing balances. It rejects malformed or timezone-naive inputs, treats future-dated observations as stale, and emits `dispatch_authorized: false` unconditionally. The evaluator is deliberately a policy/evaluation layer, not a provider normalizer.

The evaluation records per-resource decisions and reasons. Unknown, stale, unsupported or conflicting evidence is never treated as ready. A ready result only means capacity appears available; it does not mean tests passed, a PR/MR is eligible, a commit is merge-ready, or an operation is authorized.

## Existing FSA integration points

This engine must extend rather than replace existing infrastructure:

- config/workflow-quota-costs.yml remains the workflow cost/minimum-quota source.
- scripts/includes/quota-snapshot.sh remains an existing GitHub REST quota snapshot helper; its current GitHub-specific behavior is not silently generalized.
- scripts/quota-reserve.sh and scripts/queue-manager.sh retain their existing operational behavior in this initial phase.
- scripts/dispatch-and-wait.sh and the Forge Capacity Governor retain runner admission/dispatch responsibilities.
- DOCS/quota-costs.md remains the existing quota cost and observed-cost reference.
- DOCS/forge-capacity-governor.md remains the existing runner-capacity design and operational guide.

The engine should consume normalized provider observations and existing cost metadata, then expose a read-only decision contract to #1593's CI Capacity Gate. It must not create a second quota ledger, queue, scheduler or governor.

## Provider coverage and known limitations

### GitHub Actions

Keep API request budgets separate from Actions execution capacity. REST/core and GraphQL are distinct resource buckets. Runner-slot observations are capacity signals and must preserve the scope/coverage of the endpoint or inventory used.

### GitLab CI

Keep API rate limits, shared-runner minutes, job concurrency and queue observations separate. Some GitLab account/group contexts do not expose a reliable remaining-minute balance or reset time through the available API. In those cases the adapter must return unknown/unsupported for those fields. Do not infer usage from failed pipelines, repeatedly probe, or report a synthetic balance.

### Other providers

Adapters are capability-declared. Unsupported providers/resources return unsupported or unknown; the common model does not imply that every provider exposes every resource class.

## Safety and execution boundary

The initial implementation is read-only and offline-testable:

- no live provider polling or aggressive refresh loops;
- no dispatch, retry, duplicate pipeline creation, cancellation or queue mutation;
- no runner provisioning or compute changes;
- no credential, secret, repository setting, billing or plan changes;
- no provider writes, merge, release, deployment, production activation or mirror propagation;
- no tokens, secrets or sensitive response payloads in fixtures, logs or reports.

#1011 remains the only global authorization/mutation authority. #1168 remains the canonical engine registry and #1175 remains the workflow-binding authority. Registration and binding remain pending until those canonical contracts accept this capability.

## Relationship to UAAPI

The earlier proposed path `lib/domain/quota.py` is not present on the currently inspected UAAPI `main` tree. The current UAAPI repository tree exposes a shell adapter/API layout and does not presently expose that quota-domain module at the referenced path. Therefore this PR does **not** claim direct code reuse or duplicate UAAPI normalization. The evaluator accepts the versioned normalized observation envelope as an input boundary; a future adapter bridge must be added only after the current UAAPI contract and ownership are located and reconciled.

## Implemented offline foundation

- `schemas/ci-quota-observation.schema.json`: versioned observation envelope for resource class, provider scope, units, optional balances, accounting windows, freshness, confidence, evidence and native metadata.
- `scripts/ci-quota-evaluate.py`: deterministic, provider-I/O-free evaluator with exact scope/unit matching and fail-closed states.
- `tests/fixtures/ci-quota/request-ready.json`: synthetic GitHub REST/core observation plus an unknown GitLab shared-runner-minute observation.
- `tests/test_ci_quota_evaluate.py`: tests for ready, unknown, stale, exhausted, constrained, mismatched scope, missing balance, duplicate IDs and malformed timestamps/requirements.

The evaluator is intentionally not yet wired into the existing runner admission/dispatcher or #1593 gate. The existing Forge Capacity Governor remains responsible for runner-slot admission; this engine evaluates additional normalized budget evidence. No live provider adapter is included.

## Remaining integration steps

1. Locate and reconcile the current UAAPI quota contract before implementing any adapter bridge.
2. Validate the observation JSON Schema with the repository's supported schema validator.
3. Run the targeted pytest suite and the normal PR checks on the exact head revision.
4. Integrate the read-only result with #1593 after its contract is accepted.
5. Complete #1168 registration and #1175 binding only through their canonical processes.
