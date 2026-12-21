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

FSA should reuse the provider-neutral quota observation foundation in UAAPI (lib/domain/quota.py) where the contract is suitable. This document does not define a competing domain normalizer. Any FSA-specific additions should be limited to FSA workflow requirements, capacity policy inputs, provenance and integration with #1593.

## Next implementation steps

1. Compare the UAAPI quota observation schema/normalizer with the FSA requirements in #1618.
2. Audit the existing quota-cost, snapshot, instrumentation, queue and Forge Capacity code paths.
3. Agree versioned observation, requirement and evaluation contracts before adding duplicate schemas.
4. Add synthetic GitHub/GitLab fixtures, including unknown GitLab minute/reset data.
5. Implement deterministic offline evaluation and tests.
6. Integrate the read-only result with #1593 after its contract is accepted.
7. Complete #1168 registration and #1175 binding only through their canonical processes.
