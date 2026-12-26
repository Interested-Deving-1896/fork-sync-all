# Agnostic Synchronization Engine (ASE)

## Status and intent

ASE is a proposed provider-neutral coordination engine for synchronization across repositories, branches, files, configuration, metadata, artifacts, and compatible external systems. It defines a common synchronization contract and coordinates specialized FSA engines and provider adapters; it is not a replacement implementation for every existing sync workflow.

The initial architecture tranche has been followed by an offline contract and read-only planning prototype. No provider adapter, network collector, workflow activation, registry entry, or live synchronization behavior has been added.

## Why this is a distinct engine

FSA already contains specialized synchronization capabilities. In particular:

- **Branch Synchronization Engine (#983)** classifies PR branch ancestry and plans guarded refreshes of existing PR branches.
- **Agnostic Branch Rebuilder Engine (ABRE, #1665)** describes reconstruction of intended changes on a newly pinned base.
- **Registered-import synchronization** handles configured upstream repository imports.
- **Mirror-chain workflows / Agnostic Mirror Chain Infrastructure Engine (AMCIE, #1662)** describe outbound mirror topology, policy, and propagation infrastructure.
- Template, README, OTA, and other subsystem workflows own their own domain-specific reconciliation rules.

ASE must not duplicate these engines or create a competing writer. It supplies the cross-domain synchronization model: identity, authority, direction, scope, desired state, observed state, comparison, conflict classification, policy evaluation, execution delegation, and post-operation verification. Specialized engines remain authoritative for their domain-specific plans and writes.

## Goals

1. Provide a provider- and format-neutral synchronization vocabulary and lifecycle.
2. Represent source and target identities, authorities, directionality, scope, and ownership explicitly.
3. Compare revision-pinned desired and observed state, detecting drift, missing objects, divergence, conflicts, and incomplete evidence.
4. Produce deterministic, explainable, machine-readable plans with per-object outcomes and blockers.
5. Coordinate existing specialized engines through explicit capability contracts rather than reimplementing them.
6. Support one-way, bidirectional, fan-out, fan-in, and staged synchronization only where authority and conflict policy are explicit.
7. Make synchronization auditable, resumable, idempotent, and safe under partial failure.
8. Keep provider-specific behavior behind narrowly scoped adapters.

## Non-goals

ASE does not, by itself:

- replace Branch Synchronization Engine, ABRE, registered-import synchronization, AMCIE, or any existing domain-specific workflow;
- assume that similarly named branches, repositories, files, or artifacts are equivalent;
- infer authority from recency, default-branch names, organization names, or availability;
- resolve semantic conflicts automatically or discard divergent data;
- execute untrusted code, install dependencies, or build imported content during discovery;
- bypass repository protections, approval requirements, quota gates, or provider policies;
- merge PRs/MRs, force-push, rewrite history, change visibility/settings/secrets, rotate credentials, release, deploy, or propagate mirrors without separately authorized domain-specific execution;
- treat an API acceptance response as proof that synchronization completed.

## Canonical lifecycle

1. **Discover** — enumerate only explicitly scoped sources, targets, and object classes; record pagination/completeness and access limitations.
2. **Identify** — normalize provider-qualified identities without collapsing distinct objects that merely share names.
3. **Pin** — capture exact source and target revisions, object IDs, timestamps where relevant, and provenance.
4. **Establish authority** — require an explicit authority graph and direction for every synchronization relationship. Reject ambiguous or cyclic authority.
5. **Observe** — collect target state without mutation and record evidence quality.
6. **Compare** — classify each object as identical, source-ahead, target-ahead, missing, divergent, conflicting, unsupported, or unknown.
7. **Plan** — produce deterministic operations, dependencies, preconditions, expected effects, risk, and blockers. Unknown or incomplete evidence fails closed.
8. **Qualify** — validate policy, ownership, compatibility, integrity, licensing/provenance where applicable, quotas, protections, and authorization.
9. **Execute by delegation** — only a domain-specific executor with a separately reviewed writer boundary may perform approved operations. Re-read state immediately before writes and use compare-and-swap preconditions where supported.
10. **Verify** — independently read back exact resulting identities/revisions and validate expected postconditions. An accepted request without read-back remains pending or unknown.
11. **Record and resume** — persist an append-only outcome/evidence record; safely resume only idempotent operations whose preconditions still hold.

A plan is not an execution authorization. Each execution request must be bound to an exact source revision, target identity, target revision, operation set, policy decision, and authorization decision.

## Synchronization modes

- **Observe**: collect and normalize state; no writes.
- **Compare**: calculate drift and conflicts; no writes.
- **Plan**: emit proposed operations and blockers; no writes.
- **Reconcile**: execute only through an explicitly enabled domain adapter after authorization and policy gates.
- **Verify**: independently confirm postconditions; no additional writes unless a new authorized plan is issued.

Observe, compare, plan, and verify are the default supported modes for the initial architecture. Reconcile is a future capability and remains disabled by default.

## Core contracts

Every synchronization request should declare:

- schema and engine contract version;
- run/request ID and idempotency key;
- provider-qualified source and target identities;
- object class and explicit path/object scope;
- authority owner, direction, and relationship type;
- exact source and target revision pins;
- completeness and provenance evidence;
- comparison strategy and supported capabilities;
- conflict policy and deletion/tombstone policy;
- exclusions and protected paths/objects;
- quota/capacity constraints and policy results;
- authorization reference and permitted operation set;
- expected postconditions and verification method.

Every result should include the same request identity and pins, a deterministic per-object classification, planned/performed operations, skipped items, blockers, conflicts, retryability, partial-failure state, verification evidence, and timestamps. Missing required evidence must be represented as unknown, never silently defaulted to safe.

## Authority and conflict rules

- Authority is declared per relationship and object scope; it is not inferred from whichever side changed last.
- Bidirectional synchronization requires an explicit merge/ownership policy and conflict strategy before planning writes.
- Concurrent changes on both sides are divergent until a domain-specific resolver proves a safe result or a human decides.
- Deletion propagation requires an explicit tombstone/deletion policy; absence alone is not proof of deletion intent.
- Protected or excluded objects remain untouched.
- Cycles in authority relationships, ambiguous ownership, incomplete inventories, stale pins, and unsupported object types block affected operations.
- A partial run must report exactly which objects were verified, pending, blocked, or changed; it must not claim global success.

## Integration boundaries

ASE should coordinate, not absorb, the specialized engines:

| Capability | Owner | ASE relationship |
|---|---|---|
| PR branch ancestry and refresh planning | Branch Synchronization Engine (#983) | Consume its typed plan and verification result |
| Reconstructing changes on a fresh base | ABRE (#1665) / AFBRE (#1514) | Treat reconstruction as a specialized branch operation |
| Upstream repository intake | Registered-import synchronization | Consume its source/target identity and import policy |
| Mirror topology and propagation | AMCIE (#1662) and existing mirror workflows | Consume topology and policy; do not create a second propagation path |
| Template and README reconciliation | Existing template/README subsystems | Delegate domain comparison and execution |
| Other providers and object types | Future adapters | Require capability declaration, contract tests, and explicit authorization |

Adapters must declare supported operations, identity semantics, revision model, pagination guarantees, conditional-write support, rate limits, and verification capabilities. Unsupported guarantees must be surfaced as limitations, not simulated.

## Safety and authorization

FSA Global Authorization Gate #1011 remains authoritative. ASE cannot grant itself permissions or convert a read-only plan into permission to write. Authorization must be checked again at the executor boundary, not only when a plan is created.

The architecture preserves these defaults:

- read-only discovery, comparison, planning, and verification;
- no implicit provider writes or workflow dispatch;
- no merge, force-push, protected-ref update, credential/settings mutation, release, deployment, or mirror propagation;
- exact-target allowlists and revision pins for any future writer;
- fresh pre-write reads, conditional writes, idempotency, independent post-write read-back, and fail-closed partial-failure handling;
- independent review and exact-head CI before any merge consideration.

## Implementation tranche 1: offline contract and planner

The current branch adds a deliberately narrow offline foundation:

- `schemas/agnostic-sync-snapshot.schema.json` defines version-1 provider-qualified source/target identities, revision pins, authority, completeness, and per-object presence/digests. It uses JSON Schema Draft 2020-12, matching the dialect already used by FSA schemas; the draft label is a schema-standard version, not a claim about the current calendar year.
- `scripts/ase-plan.py` validates core request invariants and emits stable per-object classifications and proposed copy directions. It has no network client, provider integration, filesystem mutation, or execution path.
- `scripts/validate-ase-snapshot.py` validates input snapshots against the published Draft 2020-12 schema, including date-time format checks; it is wired into the existing validator CI job.
- `tests/test_ase_plan.py` covers deterministic ordering, source/target authority, incomplete evidence, ambiguous authority, non-executable observe mode, rejected reconcile mode, duplicate identities, and read-only CLI behavior.
- `tests/test_ase_schema.py` covers schema validity, fixture acceptance, missing required fields, invalid timestamps, and unknown-property rejection.
- `tests/fixtures/ase/source-authoritative.json` is synthetic test data only.

The planner emits `execution_enabled: false` in every result. A proposed copy is a description of a possible next operation, not a queued write or authorization. Missing objects are never interpreted as deletion instructions. The schema is now validated by a dedicated CLI and by the existing pytest CI job using `jsonschema` 4.x; this dependency is confined to the validation/test job and is not required by the offline planner.

## Implementation tranche 2: read-only coordinator

The branch now includes a first cross-engine coordination utility:

- `scripts/ase-coordinate.py` accepts one JSON envelope per engine (`engine_id` plus a version-1 plan) and aggregates classifications, proposed operations, and blockers while preserving engine provenance and revision pins.
- The coordinator sorts engines and object outcomes deterministically, rejects duplicate engine IDs, unsupported modes, malformed records, and any plan whose `execution_enabled` value is not exactly `false`.
- Incomplete engine plans remain visible and contribute to an explicit incomplete-engine count; they are not silently dropped or promoted to complete.
- `tests/test_ase_coordinate.py` covers deterministic aggregation, provenance, incomplete evidence, duplicate IDs, unsupported/executable plans, and the CLI output contract.

This tranche coordinates already-produced plans; it does not yet invoke existing engine planners or provider collectors. It performs no network access, filesystem writes, repository mutations, workflow dispatch, or authorization decisions. Its aggregate output always sets `execution_enabled: false`.

## Suggested implementation milestones

1. **Contract and terminology** — approve this architecture and align it with #1011 and the existing engine contracts.
2. **Offline model** — add versioned request/result schemas, deterministic state classifier, fixtures, and unit tests using synthetic snapshots only.
3. **Coordinator planner** — produce cross-domain plans by invoking existing planners through stable interfaces; no network or writes.
4. **Evidence adapters** — add read-only provider collectors with pagination/completeness tests and explicit capability reporting.
5. **Verification framework** — normalize read-back evidence and partial-failure states.
6. **Separately authorized executors** — implement one domain at a time, each with its own threat model, writer-boundary review, exact-target authorization, compare-and-swap protections, and rollback/recovery plan.

No later milestone is implicitly approved by acceptance of an earlier one.

## Acceptance criteria for the initial implementation tranche

- The ownership boundary with #983, ABRE, registered-import synchronization, and AMCIE is explicit.
- Authority, direction, identity, revision pins, conflicts, deletions, completeness, and partial failure are defined.
- Read-only defaults and #1011 enforcement are explicit.
- The offline planner is deterministic and cannot execute proposed operations.\n- Synthetic tests cover the fail-closed cases.\n- No existing workflow, manifest, registry, credential, provider setting, or mirror destination is changed.
- Independent review and exact-head CI are required before merge.


## Implementation tranche 3: typed adapter capability contract

The branch now defines `schemas/agnostic-sync-adapter.schema.json`, a versioned declaration for provider adapters. It requires an adapter/provider identity, identity and revision semantics, supported object types, read/write operation declarations, pagination and inventory-completeness signals, conditional-write support, read-after-write verification, and an explicit rate-limit envelope.

The schema rejects any adapter declaration that enables execution. If an adapter advertises write operations, it must also declare conditional writes and read-after-write verification; this is a capability-contract requirement, not authorization to execute. A synthetic read-only GitHub-shaped fixture exercises the contract without contacting GitHub or representing live provider evidence. Tests cover valid read-only declarations, unsafe writer capability declarations, and attempted execution enablement.

The contract intentionally does not claim that a provider adapter exists. It makes the minimum guarantees and limitations machine-readable before an adapter implementation is considered. Future adapters must add provider-specific contract tests for identity stability, pagination completeness, revision pinning, rate limits, conditional requests, and independent verification.
