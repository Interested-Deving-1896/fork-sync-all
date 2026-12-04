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


## Live-operation governance and mutation boundary engines

The three proposed capabilities are accepted as distinct domain responsibilities in the architecture. They must integrate with the existing global authorization and self-operation lifecycle; they do not create parallel authorization, evidence-storage, queue, quota, Forge-capacity, lease, or workflow-dispatch authorities.

| Engine | Authoritative responsibility | Inputs | Required outputs | Hard boundary |
|---|---|---|---|---|
| **Live-Operation Boundaries Engine** | Classifies and enforces the allowed operating mode for each requested action and each lifecycle transition | Operation intent, target/scope, side-effect classification, caller identity, authorization decision from #1011, lifecycle state from #962, policy version | Explicit mode (`observe`, `plan`, `non_live_implement`, `live_mutate`), allowed/denied capabilities, boundary reason codes, required approvals and postconditions | Cannot grant authorization, infer consent, broaden scope, or convert a plan/test result into permission. Missing, ambiguous, expired or out-of-scope authorization fails closed. |
| **Available Evidence & Existing Safeguards Engine** | Builds a decision-grade evidence assessment and verifies that applicable safeguards are present and satisfied | Exact commit/revision, source provenance, timestamps/freshness, CI results, reviews, policy/config versions, ownership/authority registry, safeguard definitions and prior operation evidence | Evidence manifest, freshness/completeness/confidence status, safeguard matrix, gaps/conflicts, unsupported-claim warnings, explicit `ready` / `not_ready` / `blocked` assessment | Cannot manufacture evidence, treat skipped checks as passes, treat absence as success, or waive a safeguard. It assesses evidence; it does not authorize mutations. |
| **Provisioning, Dispatch & Queue/Forge Mutation Engine** | Coordinates the execution adapter for explicitly authorized provisioning, workflow dispatch, queue changes and Forge mutations | Approved operation plan, authorization reference from #1011, boundary decision, evidence/safeguard assessment, idempotency key, target scope, existing queue/Forge/lease admission decisions | Mutation request and audit record, provider response, observed postconditions, cleanup/rollback evidence, reconciliation result | It is not an independent governor. It must call the existing provisioning/provider adapters and queue, Forge, quota, lease and workflow authorities. No direct bypass, shadow queue, shadow quota, duplicate Forge admission, or implicit dispatch. No mutation unless every gate is satisfied. |

### Shared operation state machine

Every consequential operation follows the #962 lifecycle and records a monotonic, auditable state transition:

1. `discovered`: identify the exact target, caller, requested action and affected scope.
2. `planned`: produce a deterministic plan, including expected changes, dependencies, rollback/cleanup strategy and idempotency key.
3. `evidence_assessed`: bind evidence to exact revisions and sources; record freshness, completeness, conflicts and safeguard results.
4. `authorization_checked`: obtain a current, scope-specific decision from #1011. A prior approval is reusable only when its subject, scope, action, expiry and policy version still match.
5. `admitted`: consume the existing Forge/queue/quota/lease admission decisions as applicable; do not duplicate their state.
6. `executing`: perform only the authorized action through the designated adapter, with bounded timeout, retry policy and cancellation behavior.
7. `verified`: verify provider-side postconditions independently of the request/dispatch response.
8. `reconciled`: compare desired, reported and observed state; record drift, cleanup, rollback or unresolved exceptions.
9. `reported`: publish the final outcome and evidence references, including any incomplete or blocked stages.

A failed or uncertain transition must not silently advance. Retry is allowed only when the operation is demonstrably idempotent or protected by a provider-supported idempotency/fencing mechanism. An ambiguous mutation outcome enters reconciliation; it must not be blindly repeated.

### Evidence and safeguard rules

- Evidence is bound to an immutable commit/revision, target resource, source identity, observation time, retrieval time and policy/schema version where applicable.
- Distinguish `passed`, `failed`, `skipped_not_applicable`, `skipped_condition_false`, `blocked`, `cancelled`, `timed_out`, `incomplete`, `stale` and `unknown`. Only an explicitly required check that completed successfully for the exact target revision satisfies a required gate.
- A green workflow summary is insufficient if required jobs were skipped, omitted, stale, run against another SHA, or did not exercise the relevant behavior.
- Safeguards are evaluated per action and scope: identity and authorization, least privilege, environment/protection rules, isolation/trust, resource and quota admission, concurrency/lease ownership, idempotency, backup or rollback, cleanup, auditability and postcondition verification.
- Record both positive evidence and evidence gaps. Confidence is not a substitute for a required safeguard.
- If evidence conflicts, is stale, is inaccessible, or cannot be tied to the requested target, the assessment is `not_ready` or `blocked`; never infer readiness from silence.

### Mutation authority and adapter contracts

The Provisioning, Dispatch & Queue/Forge Mutation Engine is an orchestration facade, not a new owner of the systems it coordinates:

- **Global authorization:** #1011 remains the sole authority for permission to mutate.
- **Lifecycle:** #962 remains the discover → plan → authorize → execute → verify → reconcile/report coordinator.
- **Runner provisioning, lifecycle and leases:** #1015 and the designated provider adapter remain authoritative for runner lifecycle and lease semantics.
- **Runner management and placement:** #1163 and the plan/placement capabilities remain responsible for runner management and explainable placement; a placement result is not dispatch permission.
- **Queue, quota and Forge:** existing Queue Manager, Quota Reserve, Forge Capacity Observer/Manager, Runner Status and Flush Lifecycle retain their state and admission decisions.
- **Workflow dispatch:** the designated workflow/Actions adapter performs dispatch only after the boundary, evidence, authorization and existing admission gates succeed.
- **Worktree lifecycle:** #1014 retains worktree ownership and workspace lease semantics.

Adapters must declare supported operations, required permissions, side-effect classes, idempotency guarantees, timeout/retry behavior, provider response semantics, independent postcondition checks, cleanup and rollback limitations. Unsupported or unverifiable operations remain disabled rather than falling back to direct API calls.

### Implementation phases and acceptance gates

1. **Non-live contracts:** define schemas and fixtures for operation intent, boundary decisions, evidence manifests, safeguard assessments, authorization references, mutation plans and execution results.
2. **Pure policy evaluation:** implement deterministic mode classification and evidence/safeguard evaluation with offline fixtures, stale/future evidence, missing checks, skipped jobs, conflicting policy versions, scope mismatch and expired-authorization tests.
3. **Read-only integration:** consume existing CI, review, queue, Forge and runner evidence; emit explainable readiness reports without changing external state.
4. **Mutation adapter simulation:** exercise fake provider/queue/Forge/Actions adapters with idempotency, duplicate requests, partial failure, timeouts, cancellation, ambiguous outcomes and rollback tests.
5. **Protected live pilot:** only after a separate, explicit authorization for the exact target/action/scope, security and credential review, provider capability verification, rollback/cleanup plan and successful non-live acceptance tests. Use a disposable isolated target and verify postconditions independently.
6. **Incremental expansion:** expand one operation class and provider at a time; retain kill switches, audit trails, reconciliation and fail-closed behavior.

Acceptance requires proof that an unauthorized request cannot mutate state; stale or incomplete evidence cannot pass a gate; skipped jobs are never counted as successful checks; queue/Forge decisions are delegated rather than shadowed; duplicate/retried requests cannot create duplicate effects; and every attempted mutation ends in verified success or an explicit reconciled failure/unknown state.

**Current status:** these three capabilities are now specified as an architecture design in this PR branch only. They are not yet implemented as executable engines or live adapters. No provisioning, workflow dispatch, queue mutation, Forge mutation, credential change, runner routing change or environment change is enabled by this specification.


## Memory Citation & Provenance Engine

FSA should include a **Memory Citation & Provenance Engine** as a provider-neutral provenance capability. It makes claims derived from stored memory, prior decisions, conversation summaries, project notes or other authorized context sources traceable and reviewable. It is related to, but distinct from, the Available Evidence & Existing Safeguards Engine: the memory engine resolves and describes memory-source provenance; the evidence/safeguards engine evaluates whether that provenance is sufficient for a particular decision.

This is an FSA-native capability. It must not depend on ChatGPT's `<MemoryCite />` presentation component, internal memory implementation, or any one model/vendor's citation syntax.

### Responsibilities

- Resolve a memory-derived claim to one or more authorized source references, such as a conversation/message reference, project document and revision, issue/PR/commit, or an explicitly consented external memory provider record.
- Preserve the distinction between a remembered statement, a user-confirmed decision, an observed fact, an inference and a currently verified fact.
- Record provenance metadata: source type and stable reference, source owner/scope, source revision or timestamp, retrieval time, applicable retention/consent basis, transformation or summarization lineage, and confidence/limitations.
- Generate portable FSA citation records and render them through provider-specific adapters without making the underlying record depend on a UI marker.
- Detect stale, superseded, conflicting, incomplete, inaccessible or withdrawn source references; mark the citation accordingly rather than silently treating it as current.
- Support claim-level citations, including multiple supporting sources and explicit counter-evidence. A citation must support the specific claim it accompanies.
- Provide an audit trail for citation resolution and validation while minimizing retained content.

### Non-responsibilities and safeguards

- It is not a general-purpose memory database, vector store, conversation archive, or replacement for existing project/file/source systems. It references authorized sources; it does not silently copy every source into a new FSA store.
- It does not create, modify, infer, or delete user memory and cannot override source-system retention, consent, access-control or deletion rules.
- It must not expose secrets, credentials, sensitive personal data or private content in citation metadata. Use opaque references and least-privilege access.
- It cannot turn a remembered claim into a verified current fact. For changing facts, require current authoritative evidence and identify the verification time.
- It cannot treat a citation's existence, confidence score or source count as proof of correctness, authorization or safeguard satisfaction.
- If the source is unavailable, ambiguous, withdrawn, stale or outside the caller's access scope, emit an explicit unresolved/limited status; never fabricate a citation or fall back to a guessed source.
- Respect user requests not to surface a topic or source. Respect source deletion and retention policies; derived citation records must not preserve deleted source content in violation of those policies.

### Canonical record and status model

Each citation record should carry, where available:

- `citation_id`, `claim_id`, schema version and creation/retrieval timestamps;
- source type, opaque stable source reference, source revision/message identifier and source timestamp;
- source scope/owner and access-control decision reference (not credentials);
- claim relationship (`supports`, `contradicts`, `qualifies`, `supersedes`, `derived_from`);
- provenance lineage for summaries or transformations, including upstream source references;
- epistemic class (`remembered`, `user_confirmed`, `observed`, `inferred`, `currently_verified`);
- freshness and resolution status (`resolved_current`, `resolved_stale`, `superseded`, `conflicted`, `unavailable`, `withdrawn`, `access_denied`, `unresolved`);
- confidence/limitations and verification requirements.

Unknown fields remain explicitly unknown. Do not assign a numeric confidence where the source cannot support one. A source timestamp is not the same as the retrieval or verification timestamp.

### Integration and authority boundaries

- **#1168 canonical engine manifest:** register this as a domain capability only after its contract, owner and workflow bindings are defined; do not create a second registry.
- **#962 lifecycle:** resolve citations during evidence assessment and include citation status in the operation's evidence manifest and final report.
- **Available Evidence & Existing Safeguards Engine:** consumes citation records to assess freshness, completeness, conflicts and decision relevance. It remains the decision-grade evidence assessor.
- **Existing source authorities:** conversations, project files, GitHub/GitLab records, connected providers and other memory sources remain authoritative for their own content, permissions and retention. FSA stores references and minimal provenance, not shadow copies.
- **Reporting and audit capabilities:** display source type, date/revision, claim relationship and limitations; provide a route to inspect the source only when the caller is authorized.
- **Authorization and privacy:** #1011 remains the sole global mutation authorization authority. Citation resolution is read-only by default and never grants access to a source.

### Delivery and acceptance sequence

1. Inventory existing FSA provenance, evidence-manifest, source-reference and reporting contracts; reuse them where suitable.
2. Define a versioned citation schema and a provider-neutral source-reference interface, with fixtures for conversations, project files and repository records.
3. Implement deterministic claim-to-source binding and lineage validation as a pure/offline capability.
4. Add negative tests for fabricated references, wrong-revision support, stale/superseded sources, conflicting sources, inaccessible sources, withdrawn sources, privacy leakage and unsupported claim/source relationships.
5. Integrate citation status into evidence assessment and reporting without creating a second evidence store or memory archive.
6. Add read-only source adapters one at a time, honoring each provider's access and retention controls.
7. Consider write-capable memory integrations only with separate, explicit authorization, source-provider support and deletion/retention semantics.

Acceptance requires every emitted citation to resolve to a real authorized source reference; every claim/source relationship to be explicit; stale, conflicting, withdrawn and inaccessible sources to be visibly marked; no unsupported claim to be upgraded to verified fact; and no secret or prohibited personal content to be copied into citation metadata.

**Current status:** the architecture specification, version-1 JSON Schema, initial positive/negative contract fixtures, and integration into the existing runner-contract validation workflow are implemented on this PR branch. An initial deterministic, offline resolver now evaluates only caller-supplied source-registry snapshots and fails closed for missing, duplicate, inaccessible, withdrawn, superseded, stale and future-dated records. Freshness is based on the registry observation time, distinct from source modification time, and a registry access-decision reference is required. Its unit tests are included in the existing validation workflow. This is not yet a real source-existence or authorization adapter: the resolver does not authenticate the registry producer or prove that its access-decision reference is genuine; those checks belong to a future authorized adapter. Provider adapters, authenticated access-control decisions, evidence/reporting integration, and #1168/#1175 registration remain outstanding. No memory source is accessed, no memory store is created, and no write-capable provider integration is enabled.
