# Platform Reliability, Quota & Incident Management Engine

**Status:** draft implementation contract; observe-only baseline  
**Target:** FSA canonical repository  
**Scope:** Git platforms, CI providers, runner backends, API services, and derived/mirrored platforms  
**Governance:** FSA #1011 Global Authorization Gate

## 1. Purpose

Introduce one platform-agnostic FSA control-plane engine that measures, correlates, diagnoses, and safely mitigates provider quota exhaustion, runner/CI capacity failures, API throttling, service errors, crashes, blockers, and outages.

The engine is a coordinator over provider adapters. It must not replace existing provider-specific engines or create a competing synchronization/writer path. Existing quota and rate-limit workflows remain leaf implementations until an explicit migration review approves consolidation.

## 2. Name and internal subsystems

**Platform Reliability, Quota & Incident Management Engine (PRQIME)**

- **Quota & Rate-Limit Manager:** API primary/secondary limits, per-minute throttles, compute-minute budgets, concurrency limits, storage/artifact quotas, reset windows, and provider-specific usage accounting.
- **Runner & CI Capacity Manager:** queue depth, pending age, runner availability, executor capacity, job duration, cancellation/failure patterns, and authorized execution routing.
- **Platform Health & Incident Manager:** provider/API health, pipeline/job failures, crashes, outages, error fingerprints, correlated events, incident timelines, evidence, and recovery verification.
- **Remediation Planner:** proposes deterministic, idempotent, bounded actions; executes only when the relevant authorization gate is independently satisfied.

These are subsystems of one engine, not separate competing engines.

## 3. Existing capability assimilation

### GitLab-Enhanced

The inspected GitLab-Enhanced repository already contains useful building blocks:

- `.github/workflows/quota-monitor.yml`, `quota-reserve.yml`, `rate-limit-rerun.yml`, and `rate-limit-status.yml`.
- `scripts/check-rate-limits.sh` reads GitHub REST rate-limit buckets and GitLab authenticated API rate-limit headers.
- `scripts/includes/quota-snapshot.sh`, `quota-instrument.sh`, and quota cost/reserve scripts provide GitHub API pre-flight, instrumentation, and queue-priority patterns.
- `abstraction/runner` defines a runner interface and currently includes Incus VM and Blacksmith implementations.

Important boundary: the inspected quota workflows are principally GitHub API quota controls. The GitLab check samples authenticated API response headers; it is not evidence of GitLab shared-runner compute-minute accounting. GitLab compute-minute usage needs its own supported usage-report adapter (for example, the read-only group usage audit already being prepared in FSA's GitLab ops work).

GitLab-Enhanced should be integrated through version-pinned adapters and capability contracts. Do not duplicate its existing quota workflows or assume its runner implementations are production-ready merely because interfaces exist.

### Existing FSA

FSA already has GitHub-centric quota snapshots, instrumentation, quota reserve, rate-limit status, retry-after-reset, and a quota-cost inventory. PRQIME should normalize and coordinate those capabilities rather than replace them. GitLab compute-minute attribution and platform-wide incident correlation are the primary gaps to close.

## 4. Provider adapter contract

Each adapter advertises explicit capabilities and returns normalized, timestamped evidence. An adapter may report a capability as `supported`, `unsupported`, or `unknown`; unknown must never be interpreted as healthy.

Minimum adapter operations:

1. `identity()`: provider, account/namespace, API base, adapter version, and capability set.
2. `quota_snapshot()`: resource, limit, used, remaining, unit, window/reset, source, and observation time.
3. `runner_snapshot()`: runner identity/type, online state, tags/labels, capacity, queue depth, and last contact where supported.
4. `ci_snapshot()`: pipeline/job state, queued age, failure category, retry metadata, and exact commit/ref.
5. `health_snapshot()`: provider health endpoint/status and observed API reachability.
6. `events(since, cursor)`: bounded, paginated event retrieval with cursor persistence and idempotent delivery.
7. `diagnose(event)`: normalized failure class, confidence, evidence references, and suggested runbook.
8. `plan_remediation(incident)`: proposed action, prerequisites, blast radius, expected effect, rollback, and required authorization.
9. `execute_remediation(plan)`: unavailable unless the provider adapter and policy explicitly authorize that exact action.

No adapter may silently widen scopes, switch identities, or route around a provider's quota enforcement.

## 5. Normalized resource model

Adapters should map provider-specific names to these resource classes while retaining the original provider fields:

- `api_primary`, `api_secondary`, `api_per_minute`, `api_concurrency`
- `ci_compute_minutes`, `ci_job_concurrency`, `ci_queue_capacity`
- `runner_capacity`, `runner_availability`, `runner_registration`
- `artifact_storage`, `package_storage`, `bandwidth`
- `service_health`, `provider_outage`

Every observation records provider/platform, namespace/project, resource class, raw source, observed value/unit, limit/window/reset, timestamp, confidence, and correlation IDs. Preserve raw headers/error codes and provider-native IDs for auditability. Never combine unlike units or billing windows into one aggregate.

## 6. Detection and mitigation policy

- Use provider-returned `Retry-After`, reset timestamps, and rate-limit headers; apply bounded exponential backoff with jitter when no reset is supplied.
- Cache stable reads, use conditional requests, paginate deliberately, batch where supported, deduplicate work by provider + repository + event + exact head SHA, and avoid polling when webhooks/events suffice.
- Use workflow `rules:changes`, path filters, concurrency groups, and a single canonical trigger where safe. Do not suppress required security, correctness, or merge-gate checks to save quota.
- Maintain provider-specific budgets and reserved capacity for critical recovery/containment work. Fairly schedule low-priority work and prevent retry storms.
- Distinguish API throttling from CI compute-minute exhaustion. API backoff cannot resolve compute quota exhaustion; compute exhaustion requires usage attribution, reduced eligible job consumption, an authorized runner with a distinct billing/ownership model, or provider quota replenishment.
- A self-hosted or external runner is eligible only when its ownership, isolation, trust boundary, capacity, data residency, secrets exposure, artifact handling, and cost are approved. GitLab-Enhanced's Incus VM runner is a candidate backend, not an automatic bypass.
- Do not evade limits through token/account/IP rotation, hidden identities, parallel clients, or provider-account sharding.

## 7. Incident lifecycle

Normalize events into: `detected → triaged → diagnosed → planned → authorized → executing → verified → resolved`, with `blocked`, `unknown`, and `reopened` states.

Each incident contains:
- stable incident ID and deduplication fingerprint;
- provider, platform, account/namespace, project, pipeline/job/runner IDs;
- severity, first/last seen, affected scope, and user impact;
- exact error/status/headers, reset time, log/evidence references, and confidence;
- correlated events and timeline;
- suspected cause vs confirmed cause (never conflate them);
- remediation proposal, required authorization, execution record, verification evidence, and rollback.

A failed remediation is not a resolved incident. Recovery requires a fresh provider/runner/CI observation.

## 8. Authorization and fail-closed defaults

The initial policy is observe-only:

- Read-only inventory, snapshots, diagnosis, incident creation, reporting, and dry-run plans are allowed.
- Bounded retry-after-reset may be proposed, but automatic retry/dispatch is disabled by default.
- Cancelling queued jobs, changing runner assignments/settings, changing schedules, altering concurrency, changing quota/billing settings, creating runners, changing credentials, or dispatching pipelines require separate action-specific authorization.
- No merges, auto-merges, branch writes, mirror propagation, releases, deployments, credential operations, or destructive cleanup are granted by this engine.
- Missing, stale, malformed, or contradictory quota/health data fails closed: mark `unknown`, do not infer healthy, and do not execute a write.
- The engine must honor #1011, DRY_RUN, and existing subsystem-specific writer gates. A global engine flag cannot override a narrower gate.

## 9. Initial adapter roadmap

| Adapter | Initial scope | Evidence / limitation |
|---|---|---|
| GitHub Actions | API buckets, secondary throttles, workflow runs/jobs, runner/queue signals | Assimilate existing FSA quota snapshot, instrument, reserve, and rate-limit workflows. |
| GitLab CI | Authenticated API headers, group/project compute-minute usage, pipelines/jobs, runner inventory | Separate API rate limits from compute-minute quota; usage-report access may require GraphQL/API capability not present in the current connector. |
| GitLab-Enhanced | Existing quota scripts, runner abstraction, Incus/Blacksmith backend metadata | Reuse through pinned integration; do not treat its GitHub-specific quota controls as GitLab compute accounting. |
| Derived Git platforms | Provider capability adapters for Forgejo/Gitea, Bitbucket, Azure DevOps, Jenkins, Buildkite, and compatible APIs | Planned only; each requires independent API/runner semantics and tests before being marked supported. |

## 10. Acceptance criteria

1. Adapter capability discovery is explicit and versioned.
2. API quota and CI compute quota are separately represented and tested.
3. Missing/invalid/stale telemetry yields `unknown` and blocks remediation.
4. Retry logic honors provider reset/Retry-After, is bounded, jittered, and loop-guarded.
5. Queue/runner selection is policy-driven, auditable, and never silently crosses trust or billing boundaries.
6. Incident correlation is idempotent and retains source evidence.
7. Remediation plans declare blast radius, prerequisites, rollback, and action-specific authorization.
8. Offline fixtures cover healthy, warning, exhausted, unknown, reset, throttled, quota-exceeded, runner-offline, CI-quota-exceeded, crash, and provider-outage cases.
9. No live provider mutation is required for initial acceptance.
10. Existing FSA quota/rate-limit workflows remain authoritative until migration tests prove parity.

## 10A. Offline evidence evaluator

The first executable core is `scripts/platform-reliability-engine.py`. It accepts a JSON object with an `observations` array, validates the normalized resource/failure classes, and emits read-only assessments, stable incident fingerprints, and recommendations. The input contract is `schemas/platform-reliability-observation.schema.json`.

Example:

```json
{
  "observations": [
    {
      "kind": "quota",
      "platform": "gitlab",
      "namespace": "openos-project",
      "resource": "ci_compute_minutes",
      "limit": 400,
      "remaining": 0,
      "unit": "minutes",
      "window": "monthly",
      "observed_at": "2026-12-28T20:00:00Z",
      "source_reference": "group-usage-report"
    },
    {
      "kind": "failure",
      "platform": "gitlab",
      "namespace": "openos-project",
      "failure_class": "ci_quota_exceeded",
      "observed_at": "2026-12-28T20:00:00Z",
      "source_reference": "pipeline/123"
    }
  ]
}
```

Run locally with `python3 scripts/platform-reliability-engine.py --input observations.json`. The evaluator does not fetch credentials or contact provider APIs. Missing, malformed, stale, out-of-range, or non-finite quota evidence is reported as `unknown`; no remediation is executed. Provider adapters and live incident storage are intentionally not part of this first tranche.

## 11. Implementation sequence

1. Land the contract, normalized policy, schema, and offline validation.
2. Assimilate GitHub and GitLab API telemetry already present in FSA/GitLab-Enhanced.
3. Add GitLab group compute-minute usage as a read-only adapter and correlate with project/pipeline/job evidence.
4. Add runner capacity adapters, starting with GitLab-Enhanced's Incus abstraction after its VM isolation and lifecycle are independently verified.
5. Add incident/event correlation and deterministic dry-run remediation plans.
6. Migrate or wrap existing quota workflows only after parity and #1011 review.
7. Enable any individual remediation only through a separate authorization decision.

**Current delivery is a contract/configuration tranche, not a claim that live quota remediation or all provider adapters are operational.**
