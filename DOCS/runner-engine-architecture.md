# Runner Engine Architecture and Evidence Contracts

**Status:** Design baseline; implementation remains plan-only  
**Applies to:** `Interested-Deving-1896/fork-sync-all`  
**Related:** PR #1230, issue #1163, `DOCS/runner-orchestration-audit.md`

## Decision

FSA should adopt the requested capabilities, but should not create ten independent engines. The responsibilities overlap and several already have authoritative owners. Implement a small, provider-neutral engine family with explicit interfaces. Keep the existing Forge Capacity Observer/Manager authoritative for aggregate provider capacity and admission; do not create a second aggregate-capacity control plane.

The current runner-orchestration code in PR #1230 remains a static inventory and plan-only simulator. This document does not authorize provisioning, dispatch, reservations, credential changes, runner-label changes, environment changes, or production routing.

## Engine ownership

| Engine / capability | Authoritative responsibility | Must not do |
|---|---|---|
| **Runner Orchestration Engine** | Coordinates workflow execution contracts, eligible runner profiles, placement plans, lifecycle hand-offs and reconciliation requests | Treat a plan as dispatch authorization; create shadow queue or quota state |
| **Runner Observation & Attestation Engine** | Verifies observation source identity, provider/account scope, runner identity, owner, observation signature/transport provenance, timestamps, sequence and evidence quality | Accept self-asserted runner identity as proof; infer an individual runner from pool aggregates |
| **Resource Measurement Engine** | Normalizes measured CPU, memory, disk, accelerator and relevant utilization/pressure metrics; records configured limits separately from measured values | Substitute profile defaults or aggregate quotas for measurements |
| **Concurrency & Lease Engine** | Maintains authoritative per-runner/pool slots, active leases, reservations, expiry and no-overcommit accounting | Infer free slots from stale snapshots; bypass existing queue/quota admission |
| **Trust & Isolation Policy Engine** | Evaluates workload trust, runner isolation, network reachability, credential scope, side-effect class and policy compatibility | Weaken a boundary to find capacity; schedule untrusted code on privileged persistent runners |
| **Forge Capacity Adapter** (integration, not a second governor) | Maps the existing Forge Capacity Observer/Manager's aggregate capacity, confidence, freshness and admission result into a versioned input contract | Recalculate or override Forge admission; fan out aggregate CPU/RAM/disk to fictional runner records |

Freshness is a cross-cutting attestation rule enforced by the Observation & Attestation Engine and consumed by every decision-maker. Source identity and ownership are distinct fields: a source authenticates who supplied evidence; ownership identifies who controls the runner and its lifecycle. Measurements are distinct from declared profile capacity. Concurrency is a lease/accounting fact, not a CPU-derived estimate.

## Evidence model

Every per-runner observation must be bound to an authenticated source and include, at minimum:

- `schema_version`, stable `observation_id`, `observed_at`, `received_at`, source sequence/epoch and expiry or maximum age;
- provider, provider account/tenant, region/zone where applicable, source identity, authentication method and evidence/provenance reference;
- stable runner ID, runner group/pool, owner principal/team, lifecycle state, ephemeral/persistent classification and profile;
- architecture, OS/runtime, isolation boundary, trust classification, network policy and credential scope (never credential values);
- CPU total/available/utilized, memory total/available/utilized, disk total/available/free, accelerator type/count/capacity where applicable;
- concurrency limit, active count and lease identifiers or a verifiable reference to the authoritative lease source;
- measurement units, sampling interval, confidence/quality, and explicit unknown/unavailable fields.

The schema must distinguish `unknown`, `not_supported`, `not_measured` and numeric zero. Missing values must never be converted to zero or to profile defaults. Store raw source evidence separately from normalized values where retention policy permits. Do not persist secrets or tokens in observations.

## Freshness and verification rules

1. Authenticate the observation source and authorize it for the claimed provider/account/pool before accepting its records.
2. Bind runner identity to a provider-native immutable identifier where available; reject ambiguous or duplicate identities within the same scope.
3. Check timestamps, source sequence/epoch, expiry, clock skew and replay. A future-dated, expired, replayed, unsigned-when-signature-is-required, or unverifiable record is invalid.
4. Preserve both source time and receive time. A successful API response alone is not proof that the reported measurements are accurate.
5. Apply per-metric freshness requirements; a fresh heartbeat must not make stale disk or memory measurements fresh.
6. Record verification outcome and reason codes. Invalid evidence is quarantined/rejected and never increases schedulable capacity.
7. If evidence is absent, stale, incomplete or contradictory, defer placement or use only a separately declared safe hosted fallback.

## Resource and concurrency accounting

- Keep configured profile envelopes, provider-reported capacity, measured physical/virtual capacity, current utilization, available capacity and reserved capacity as separate values.
- Normalize units explicitly (bytes vs GiB, millicores vs cores); retain original units and raw values for audit.
- Apply conservative headroom and safety margins. Do not allocate beyond measured available capacity after reservations.
- Account for CPU, memory, disk and accelerators independently; a CPU fit cannot compensate for a memory or disk shortfall.
- Use leases with unique IDs, owner, workload, resource vector, start/expiry, renewal and release evidence. Expired leases require reconciliation, not silent optimistic release.
- Enforce per-runner and per-pool concurrency caps independently of resource fit. Unknown concurrency is zero schedulable slots.
- Make reservations idempotent and compare-and-swap/versioned. A placement plan is not a reservation.
- Add fairness, aging, starvation detection and hysteresis only when an authoritative queue/lease input exists; the current plan-only simulator does not prove multi-cycle fairness.

## Aggregate Forge capacity boundary

The existing Forge Capacity Observer/Manager remains the authoritative source for aggregate provider capacity, quota/admission and emergency reserve policy. The adapter should consume a versioned snapshot containing scope, provider/account, capacity dimensions, used/reserved/available values where supplied, observation time, confidence, freshness and admission decision.

Aggregate Forge data can constrain pool-level admission and help decide whether to defer. It cannot be expanded into per-runner identity, owner, CPU, RAM, disk, trust or concurrency observations. API rate-limit quota is not compute capacity. Conflicts between aggregate and per-runner evidence should produce a reconciliation report and conservative defer, not an automatic overwrite of either source.

## Decision pipeline

1. Inventory the workflow/job and resolve an explicit execution contract; unresolved jobs remain `unassigned`.
2. Obtain the existing queue/quota/Forge admission result.
3. Load verified, fresh per-runner observations and authoritative lease/concurrency state.
4. Apply trust, isolation, network, credential and side-effect hard filters.
5. Check each resource dimension and concurrency independently, including headroom.
6. Produce a deterministic explainable plan with source references, timestamps, policy versions and reason codes.
7. Only a separately authorized dispatch/lease controller may reserve and dispatch; require post-run completion and cleanup evidence.
8. Reconcile observed state against expected state; detect stale records, orphaned leases, drift, duplicate identities and echo/loop behavior.

## Required reason codes

At minimum: `unassigned-contract`, `source-unverified`, `identity-ambiguous`, `ownership-unknown`, `observation-stale`, `observation-future-dated`, `observation-replayed`, `measurement-incomplete`, `measurement-conflict`, `trust-boundary-mismatch`, `network-policy-mismatch`, `credential-scope-mismatch`, `resource-insufficient`, `concurrency-exhausted`, `lease-conflict`, `forge-admission-denied`, `aggregate-only-evidence`, `mutation-not-authorized`, and `safe-fallback-unavailable`.

## Delivery sequence

1. **Contract first:** define JSON Schemas for source identity, ownership, observation envelope, resource measurements, concurrency/leases and aggregate Forge snapshot. Add schema compatibility and negative tests.
2. **Read-only source adapters:** identify candidate provider APIs/agents and document their authentication, immutable IDs, metric semantics, limitations and permissions. Do not enable credentials or poll live systems in this phase.
3. **Evidence validation:** implement signature/authentication hooks, freshness, replay, duplicate identity and per-metric completeness checks using fixtures and simulated clocks.
4. **Resource/concurrency accounting:** implement deterministic normalization and lease simulation with no-overcommit, expiry, idempotency and conflict tests.
5. **Trust and placement:** connect policy evaluation to the existing plan-only placement engine; require reasoned decisions and policy-version provenance.
6. **Forge adapter:** consume existing aggregate snapshots without modifying Forge admission ownership; test stale/conflicting/aggregate-only cases.
7. **Operational pilot:** only after separate infrastructure, security, credential and user approval, pilot one low-risk workload on a disposable isolated runner. Verify provisioning, dispatch, cleanup and rollback before expanding.

## Acceptance criteria before live scheduling

- Every schedulable runner has authenticated source identity, provider-scoped runner ID, owner and lifecycle authority.
- Every required resource dimension and concurrency limit has a measured, fresh, provenance-bearing observation.
- Trust, isolation, network and credential boundaries are explicit and enforced as hard constraints.
- Unknown, stale, future-dated, replayed or conflicting evidence fails closed.
- Resource and concurrency reservations are atomic/idempotent and cannot overcommit.
- Forge aggregate admission remains authoritative and is not mistaken for per-runner evidence.
- Placement is explainable and deterministic; dispatch is separately authorized and postconditions are verified.
- A disposable pilot proves lifecycle cleanup, failure recovery and rollback.

**Current status:** PR #1230 supplies the declarative profiles, static workflow inventory, schemas, validator and plan-only placement foundation. It does not yet supply a verified live observation source, leases, runner provisioning or live scheduling. All such operations remain disabled.


## Foundation, implementation, and CI-validation authorities

The runner family also needs a dependable non-live development and validation path. These are shared platform capabilities, not seven new independent authorities.

| Proposed capability | Recommended ownership | Contract and boundary |
|---|---|---|
| Foundational engines | Shared foundation layer coordinated through the canonical engine manifest (#1168), architecture foundation (#1192), and self-operation lifecycle (#962) | Publish versioned contracts, common result/evidence envelopes, identity references, schema conventions, error/reason codes and compatibility rules. Do not create a second engine registry, journal, checkpoint store, provider adapter catalogue or authorization system. |
| Non-live implementation engine | A plan-only/offline implementation capability integrated with Prototype (#1159), Fixture (#1158), Requirements (#1157), Self-Building (#1143) and #962 | May inspect, generate patches in isolated worktrees, run local/static checks and produce reviewable diffs. It must have no provider credentials or network-write path and must not dispatch Actions, change runner routing, create/merge PRs, provision infrastructure, or write downstream repositories. |
| Workflow-schema validation engine | A reusable validation capability used by Validate Config and Runner Contract validation | Validate workflow YAML syntax/schema, typed inputs, permissions, environments, concurrency, reusable-workflow references, execution-contract bindings and policy invariants. It validates declarations; it does not dispatch workflows or treat syntactic validity as authorization. |
| Unit-test jobs engine | A CI test-job planning/reporting capability integrated with the existing test runner, local build/test environment (#1021), fixture system (#1158), and runner contracts | Discover/classify test suites, map dependencies and resource requirements, produce deterministic test-job plans, execute only in the already-authorized CI/test lifecycle, and report exact commit, suite, environment, artifacts and result. Do not create a second general-purpose scheduler or runner registry. |
| Validate Config engine | The existing Validate Config workflow as the canonical validation pipeline, with reusable validators and explicit result aggregation | Compose YAML/schema, configuration, workflow-guard, registry, contract and unit-test checks. Preserve conditional applicability: skipped means not applicable/not run, never pass. A green aggregate requires every required check to have completed successfully for the exact commit. |
| Forge and queue-management authorities | Existing Forge Capacity Observer/Manager, Queue Manager, Quota Reserve, Runner Status and Flush Lifecycle | Remain authoritative for aggregate Forge capacity/admission, queue deduplication/eviction, quota protection, run observation and pipeline lifecycle respectively. Runner placement and test-job planning consume their outputs; they do not create shadow queues, shadow quota or a second aggregate-capacity governor. |
| Lease/leasing engine | Lease capability inside the existing Runner Lifecycle & Capacity Engine (#1015), coordinated with Runner Manager (#1163) and Worktree Engine (#1014) | Provide atomic/idempotent acquire, renew, release and reconcile operations with immutable lease IDs, owner, workload, resource vector, scope, expiry, fencing/version, heartbeat and audit evidence. Worktree leases remain workspace-scoped; runner/task leases remain execution-scoped. Share primitives where appropriate without conflating their resource ownership. |

### CI validation pipeline and evidence semantics

The expected non-live pipeline is:

1. Discover the exact repository revision and applicable validation scope.
2. Validate workflow/configuration syntax and schemas.
3. Validate engine execution contracts, workflow bindings, policy/permission declarations and registry references.
4. Discover and plan unit-test jobs from declared test suites and dependencies.
5. Execute tests only in the normal authorized CI runner lifecycle; use deterministic fixtures and offline tests for development.
6. Aggregate results with explicit states: `passed`, `failed`, `skipped_not_applicable`, `blocked`, `cancelled`, `timed_out`, `incomplete`, and `unknown`.
7. Bind every result to exact commit SHA, workflow/run ID, job ID, validator/test version, inputs and evidence/artifact references.
8. Report required-check completeness separately from optional/conditional coverage. A skipped conditional check is not a successful test; an incomplete or inaccessible result cannot satisfy a required gate.

The existing **Validate Config** workflow already performs several of these functions, including YAML linting, workflow schema validation and validator unit tests. The design is to make its ownership and result semantics explicit and reusable, not to replace it with a parallel workflow. The **Validate Runner Contracts** workflow remains the focused contract/profile/inventory validator and should feed its result into the existing required-check aggregation.

### Authority and safety invariants

- #1011 remains the sole global authorization authority. Validation, test success, a plan, a lease, Forge capacity or queue admission never grants permission to perform an otherwise unauthorized mutation.
- #962 remains the top-level discover → plan → authorize → execute → verify → reconcile/report lifecycle.
- #1168 remains the canonical domain-engine manifest; #1175 owns engine-to-workflow bindings and workflow-management coverage.
- #1015 owns runner lifecycle and lease semantics; #1163 owns runner manager/load-balancing integration; #1014 owns worktree lifecycle and workspace leases.
- Existing Forge/queue/quota authorities retain their own state and decisions. Adapters may normalize evidence but may not override admission or invent capacity.
- CI may execute tests on its already-authorized CI infrastructure. The non-live implementation capability itself must remain unable to invoke live provider operations or change external state.
- A successful schema check proves conformance to the checked schema version, not semantic correctness, runtime availability, security approval, or production readiness.
- A successful unit test proves only the exercised fixture/test scope. It does not prove that a skipped workflow, unobserved runner, inaccessible provider, or untested live path is safe.

### Delivery order

1. Reuse and map the existing foundations and authorities above; record gaps rather than cloning existing components.
2. Add versioned shared validation/result contracts and deterministic offline fixtures.
3. Extend the existing Validate Config and Validate Runner Contracts checks to consume those contracts, with explicit skipped/required semantics.
4. Add test-suite discovery and deterministic unit-test job plans; integrate execution only through the existing CI runner lifecycle.
5. Add lease contracts and offline race/expiry/fencing tests under #1015/#1163/#1014; do not activate live leases.
6. Connect all results to the canonical engine manifest/workflow bindings and #962 evidence lifecycle.
7. Consider an isolated live runner pilot only after the separate authorization, infrastructure, credential, trust, cleanup and rollback criteria in this document are met.

**Status clarification:** This section is an architecture and non-live implementation plan. It does not claim that FSA already has a complete unit-test job scheduler, atomic live lease service, verified per-runner observation feed, or live runner manager. No workflow routing, queue state, Forge admission, runner labels, credentials, environments, infrastructure or downstream repository state is changed by this design.
