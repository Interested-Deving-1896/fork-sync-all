# BDFS-Native Runner, Always-On, Scheduling and Profile Hosting

Tracking: [FSA #1453](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1453)

## Purpose

Define the FSA integration boundary for exposing the versioned UAAPI through a BDFS blended namespace consumed by the BDFS-native runner. Coordinate four capabilities without duplicating existing platform authorities:

- Always-On Engine
- Agnostic Cron Job Management Engine
- Agnostic Architecture Profile Hosting Engine
- Agnostic Hardware Profile Hosting Engine

This document is an architecture proposal and offline implementation plan. It does not enable persistent services, schedules, host probes, namespace mounts or production execution.

## Authority and reuse map

| Concern | Canonical owner | Integration rule |
|---|---|---|
| Authorization | FSA #1011 | Fresh operation-scoped decision at the actual writer boundary |
| Lifecycle | FSA #962 | One discover/plan/authorize/execute/verify/reconcile lifecycle |
| Runner leases, health and capacity | FSA #1015 | Extend existing runner lifecycle; no second supervisor/registry |
| Workflow dispatch | FSA #1136 | Cron submits typed work through this authority; never dispatch directly |
| Engine identity and registration | FSA #1168 | Register capability engines in the canonical manifest |
| Engine/workflow bindings | FSA #1175 | Bind only real, reviewed workflow entrypoints |
| Architecture/bootstrap/hardware foundations | FSA #1192 | Reuse existing profiles and target model |
| Hardware capability discovery | FSA #966 and KPort | Consume read-only normalized observations; no duplicate detector |
| Provider-neutral schemas | UAAPI | Pin schema version and digest |
| Native namespace and runner | BDFS | Consume typed resources; never receive FSA credentials or authority |

## Namespace model

The API is exposed as a versioned, read-only-by-default blended namespace. Namespace identity, API reachability, cache freshness and permission to execute an operation are independent states.

A namespace descriptor should pin:

- stable namespace identifier and namespace revision;
- UAAPI API version and schema-set digest;
- source repository and immutable commit/tree identity;
- capability manifest and compatibility declaration;
- provenance, integrity metadata and observation time;
- cache freshness, offline availability and reconciliation status.

The BDFS-native runner consumes immutable schema/profile references and typed job/service resources. It must not infer that a mounted namespace authorizes a write. No token, credential, private key, provider session, FSA decision secret or sensitive hardware identifier is copied into the namespace.

Offline cache behavior must be explicit: immutable revision pinning, integrity verification, freshness policy, stale/unavailable status, bounded retention and deterministic reconciliation. A cache hit is not proof that a profile is current or that an operation is authorized.

## Engine decomposition

### Always-On

This is a registered-service policy and integration layer over FSA #1015, not a second daemon manager. It models desired state separately from observed state and reports readiness, liveness, heartbeat, lease, dependencies, restart/backoff, shutdown and resource budget. Persistent enablement is explicit and separately authorized. Restart loops, duplicate workers and split-brain leases fail closed.

### Cron job management

This is schedule definition and due-work coordination, not a replacement workflow dispatcher. Each schedule has an immutable revision; each scheduled occurrence has a deterministic identity. A due occurrence is submitted through FSA #962/#1136 and the existing runner lifecycle.

Portable schedule semantics must include IANA timezone, DST gap/fold policy, calendar interpretation, misfires, overlap/concurrency, jitter, retry/backoff, timeout and idempotency. Schedule creation, editing, enabling, pausing and execution are distinct operations. Dry-run preview and fixture-clock tests are first.

### Architecture profile hosting

Host immutable, versioned, provenance-bearing architecture profiles. Reuse #1192's architecture model. Preserve the distinction between target/build architecture and the runner's execution architecture. Compatibility must be evidence-backed and may be unknown or unsupported.

### Hardware profile hosting

Host privacy-minimized, versioned capability profiles from #966/KPort and FSA inventory evidence. Preserve distinct states for detected, visible, installed, compatible, verified-usable, unavailable, unsupported, unknown and stale. Respect host/guest/container visibility. No serial numbers or stable hardware identifiers by default.

## Evidence and failure semantics

Every operation and occurrence carries a stable identity, correlation ID, immutable input revision, status, timestamps, attempt, and redacted evidence references. Preserve partial, delayed, unavailable, stale, contradictory, unsupported and unverified outcomes. A green workflow or successful API response alone does not establish a verified postcondition.

Fail closed on stale contract digests, unknown runner identity, missing authorization, duplicate occurrence, invalid profile provenance, unsupported runner capability, quota exhaustion or incomplete reconciliation.

## Delivery sequence

1. Inventory existing runner, lifecycle, dispatch, registry, architecture and hardware contracts.
2. Pin canonical UAAPI schemas by immutable commit and digest.
3. Register the engine capabilities through #1168/#1175.
4. Implement read-only namespace/profile discovery and cron preview.
5. Add deterministic offline fixtures for DST, misfires, duplicate delivery, lease expiry, restart storms, stale profiles, cross-architecture targets and guest visibility.
6. Exercise the BDFS-native runner with local fixtures only; reconcile evidence through existing FSA lifecycle.
7. Consider live scheduling or persistent services only after separate authorization and production-readiness review.

## Explicit exclusions

No direct workflow dispatch, independent scheduler authority, second runner registry, new hardware detector, automatic service enablement, live host inspection, provider mutation, credentials, production namespace mount, deployment, mirror propagation or privileged writer activation is authorized by this proposal.
