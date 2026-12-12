# FSA Mutations Engine

**Status:** design contract / implementation not yet activated  
**Tracking:** [#1240](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1240)  
**Authorization authority:** [#1011 Global Authorization Gate](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011)

## Purpose

The Mutations Engine is FSA's provider-neutral lifecycle coordinator for state-changing operations. It makes mutations explicit, typed, target-bound, authorized, observable and independently verifiable.

It is not a universal provider client and it does not own every resource's business logic. The owning domain engine remains responsible for the domain operation and is the only component allowed to perform the actual write through its protected writer boundary.

## Component boundaries

| Component | Owns | Must not do |
|---|---|---|
| Global Authorization Gate (#1011) | Policy evaluation and authorization decision | Delegate authority to UI, prompt, agent, or workflow input |
| Mutations Engine | Request normalization, immutable plans, lifecycle, idempotency/replay, coordination, outcome state and verification orchestration | Make provider writes directly or become a second policy engine |
| Domain engine/provider adapter | Domain-specific write and provider protocol at its writer boundary | Bypass global authorization or accept unbound client-supplied targets |
| Dashboard, Union, CLI, TUI, Ad-Hoc | Request submission and presentation of plans/status/results | Hold privileged credentials or call provider write APIs directly |
| Monitoring/audit systems | Their existing operational records and evidence | Be duplicated by a new Mutations-owned journal |

Reuse existing #1059 preflight/postflight, #658 transport/retry, #962 lifecycle/orchestration, #1029 operation linkage, #1108 fleet coordination and #1131 Ad-Hoc Operations contracts. Do not introduce a duplicate scheduler, provider registry, adapter, policy authority or audit journal.

## Lifecycle

1. **Accept** a registered operation ID and schema-versioned request. Bind requester, caller, owning capability, provider, exact resource target, operation, normalized inputs and provenance.
2. **Resolve** exactly one owning engine and writer adapter. Reject unknown, ambiguous, unsupported, stale or unowned operations.
3. **Observe** the target's current state and completeness/freshness of inventory. Unknown or incomplete state is not equivalent to empty or healthy.
4. **Plan** a deterministic immutable plan. Include expected prior state, exact targets, input digest, dependencies, preconditions, postconditions, impact/risk, resource limits, expiry, idempotency key, required permission and compensation eligibility.
5. **Preview** without side effects. A dry-run must perform zero writes on every success and error path.
6. **Authorize** through #1011. The decision binds requester, plan digest, operation, target set, inputs, credential class, allowed side effects and expiry. Any change to these invalidates approval.
7. **Execute** only through the owning engine's writer boundary. Recheck authorization, expiry, target state and plan digest immediately before the write.
8. **Verify** by independent readback where available. An accepted API response is not proof of completion.
9. **Record** correlated events and evidence references in the existing audit/observability systems. Redact secrets and sensitive payloads.
10. **Compensate** only through a new separately authorized plan. Never assume rollback is safe, complete or automatic.

## Canonical operation states

- `requested`: request accepted for validation; no plan or write implied.
- `rejected`: request invalid, unsupported, ambiguous or unauthorized.
- `planned`: immutable plan created; no write performed.
- `awaiting_authorization`: plan requires an authorization decision.
- `authorized`: exact plan approved and still valid; no write implied.
- `executing`: owning writer has begun the approved operation.
- `accepted`: provider accepted the request; postconditions not yet verified.
- `completed_unverified`: writer reports completion but independent verification is unavailable or incomplete.
- `verified`: required postconditions independently confirmed.
- `partially_completed`: only a subset of planned effects completed.
- `failed`: operation failed; partial effects must still be inspected.
- `unknown`: outcome cannot be established; do not blindly retry.
- `compensating` / `compensated`: separately authorized compensation in progress / verified.

Clients must display these distinctions without collapsing them into a generic success/failure indicator.

## Required invariants

- Default deny and fail closed.
- One authorization authority: #1011.
- Authorization enforced at every actual writer, not only at API ingress or UI.
- Exact target, operation, input, plan digest, requester and credential class binding.
- Short-lived approval; revalidate state and authorization immediately before execution.
- Idempotency and replay protection; bounded retries only when operation semantics permit.
- No force flag, prompt, agent output, urgency, workflow input or client action can widen authorization.
- No hidden fan-out, mirror propagation or downstream side effects; every target must be in the approved plan.
- Dry-run has zero side effects, including updates to existing resources.
- Incomplete pagination, failed parsing, API errors, stale observations and unknown state block destructive operations.
- No credentials in plans, UI state, logs, prompts or exported evidence.
- No automatic compensation unless a separate tested contract proves it safe.
- Partial results remain visible per target; never report aggregate success when any required postcondition failed.

## Risk and approval tiers

| Tier | Examples | Required controls |
|---|---|---|
| Read-only | Inspect, diff, validate, preview | Scoped read permission; freshness and provenance |
| Low-risk reversible | Narrow metadata update on an FSA-owned test resource | Exact plan approval, dry-run parity, idempotency, readback |
| Material change | Branch/ref/file/PR/workflow/docs publication | Exact target and inputs, impact preview, #1011 approval, independent verification |
| High-impact | Delete, credential/secret changes, protection changes, deployment, production or fleet-wide actions | Separate explicit approval, stronger identity/role checks, complete inventory, bounded blast radius, recovery plan and verified postconditions |

These tiers are a starting classification, not an authorization policy. #1011 remains authoritative and may deny any operation.

## Provider and caller coverage

The inventory must include API routes, CLI commands, shell/Python scripts, GitHub Actions, GitLab CI, direct REST/GraphQL calls, provider adapters, generated routes and alternate/force paths. Every discovered writer must be registered or explicitly blocked.

Known audit concerns already recorded in #1011 include workflow-inline provider calls, onboarding dry-run leakage, GitLab critical-deploy paths, non-lease fallback behavior, incomplete inventory handling and API force paths. These findings require revision-pinned remediation and regression tests; this contract does not claim they are fixed.

## Client integration

Dashboard (#1200), KDE Union/shared Qt Quick (#944/#1211), CLI, TUI and Ad-Hoc (#1131) consume the same operation descriptors, plans, authorization outcomes and status read model. Presentation clients do not own permissions or execution. CLI/TUI must remain usable without Qt/Union.

## Initial rollout boundary

The first milestone is inventory, schemas, deterministic preview, validation and tests. Live mutation activation is disabled by default. A first execution slice may be enabled only after its exact writer is proven to enforce #1011 and tests cover denial, plan drift, expiry, replay, dry-run side effects, partial failure and independent postcondition verification.

This document is a contract proposal. It is not evidence that the runtime engine, all writer adapters, or global enforcement already exist.

## Read-only implementation milestone

The initial implementation now includes:

- `schema/mutation-request.schema.json`: versioned request shape with exact targets and no raw credential fields.
- `scripts/mutations-plan.py`: deterministic SHA-256 plan generation with no network access, credential lookup, or provider writer calls.
- `tests/test_mutations_plan.py`: tests for deterministic plans, required targets, idempotency, raw-secret rejection, missing input and refusal of non-dry-run requests.

The planner reports `execution_enabled: false`, authorization `not_requested`, and provider writes / credential access / network access as false. It does not call #1011 and does not authorize execution; the #1011 integration and writer-boundary enforcement remain future work. This is an inert planning primitive, not a live Mutations Engine.

The JSON Schema is a machine-readable contract; the current Python validator independently enforces the initial safety invariants. Full JSON Schema conformance, operation registry resolution, immutable persisted plans, expiry/freshness, concurrency/idempotency storage, audit linkage, and independent postcondition verification are not implemented by this milestone.
