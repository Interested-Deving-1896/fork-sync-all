# BDFS-Native Runner, Always-On, Scheduling and Profile Hosting

Tracking: [FSA #1453](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1453) · [Storage profile engine #1455](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1455) · [RAM storage and Always-On selection #1456](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1456) · [Swap memory and image-source subengines #1459](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1459)

## Purpose

Define the FSA integration boundary for exposing the versioned UAAPI through a BDFS blended namespace consumed by the BDFS-native runner. Coordinate six capabilities without duplicating existing platform authorities:

- Always-On Engine
- Agnostic Cron Job Management Engine
- Agnostic Architecture Profile Hosting Engine
- Agnostic Hardware Profile Hosting Engine
- Agnostic Storage Profile Hosting Engine
- Agnostic RAM Storage Profile Hosting Engine
- Agnostic Swap Memory Engine (swap-file, swap-partition, RomFS and TarBall subengines)

This is an architecture proposal and offline implementation plan. It does not enable persistent services, schedules, host probes, namespace mounts or production execution.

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
| Storage inventory and operations | Existing FSA/BDFS authorities | Host descriptive profiles only; no competing inventory or storage writer |
| Provider-neutral schemas | UAAPI | Pin schema version and digest |
| Native namespace and runner | BDFS | Consume typed resources; never receive FSA credentials or authority |

## Namespace model

The API is exposed as a versioned, read-only-by-default blended namespace. Namespace identity, API reachability, cache freshness and permission to execute an operation are independent states.

A namespace descriptor should pin stable namespace identity/revision, UAAPI API version and schema-set digest, immutable source revision, capability manifest, provenance, integrity, compatibility, observation time, cache freshness, offline availability and reconciliation status.

The BDFS-native runner consumes immutable schema/profile references and typed job/service resources. It must not infer that a mounted namespace authorizes a write. No token, credential, private key, provider session, FSA decision secret or sensitive hardware/storage identifier is copied into the namespace.

Offline cache behavior must be explicit: immutable revision pinning, integrity verification, freshness policy, stale/unavailable status, bounded retention and deterministic reconciliation. A cache hit is not proof that a profile is current or that an operation is authorized.

## Engine decomposition

### Always-On

A registered-service policy and integration layer over FSA #1015, not a second daemon manager. Model desired state separately from observed state; expose readiness, liveness, heartbeat, lease, dependencies, restart/backoff, shutdown and resource budget. Persistent enablement is explicit and separately authorized. Restart loops, duplicate workers and split-brain leases fail closed.

#### Storage profile selection and chainloading

Always-On resolves a service's storage requirements against immutable, fresh, eligible storage profiles using a deterministic, explicitly versioned selection policy. Its default is the **lowest eligible configured storage tier**, not the smallest-capacity profile and not the least-safe profile. Ranking must be explicit (for example, configured tier order with cost/latency/capability constraints); ties resolve deterministically.

RAM-backed profiles are a separate volatile profile family. They are eligible only when the workload explicitly accepts non-durable/ephemeral storage and capacity, memory headroom, visibility, isolation and lifecycle constraints pass. RAM is not the unconditional global default, and its speed does not make it a safe substitute for persistent storage.

Ordered profile chaining/fallback is permitted only when explicitly configured by a reviewed policy or service declaration. Define eligibility, promotion/fallback triggers, thresholds, hysteresis, health/freshness checks, data semantics, cleanup and recovery. Preserve profile identity and transition evidence. Prevent oscillation, data loss, duplicate writers and split-brain. Never silently downgrade a durability or consistency requirement; fail closed or report unavailable when no eligible profile meets it.

FSA's offline evaluator is `scripts/storage-profile-select.py`. It consumes an explicit JSON document containing a versioned policy and already supplied profile evidence, checks provenance eligibility separately from freshness, emits the lowest eligible profile plus an ordered eligible chain only when chaining is enabled, and returns unavailable when no tier passes. It is deterministic and performs no probes, network requests, reservations, mounts, allocation, cleanup or data movement. Its synthetic conformance suite is `tests/test_storage_profile_select.py` with `tests/fixtures/storage/selection-input.json`.

Selection and chain planning do not themselves allocate, provision, mount, resize, copy, evict or delete storage. Any actual writer remains under the owning FSA/BDFS operation path and must enforce a fresh FSA #1011 decision at the writer boundary. A profile, successful validation or transition plan is never authorization.

### Cron job management

Schedule definition and due-work coordination, not a replacement workflow dispatcher. Each schedule has an immutable revision; each scheduled occurrence has a deterministic identity. Due occurrences are submitted through FSA #962/#1136 and the existing runner lifecycle.

Portable semantics include IANA timezone, DST gap/fold policy, calendar interpretation, misfires, overlap/concurrency, jitter, retry/backoff, timeout and idempotency. Schedule creation, editing, enabling, pausing and execution are distinct operations. Dry-run preview and fixture-clock tests come first.

### Architecture profile hosting

Host immutable, versioned, provenance-bearing architecture profiles. Reuse #1192. Preserve target/build architecture separately from runner execution architecture. Compatibility is evidence-backed and may be unknown or unsupported.

### Hardware profile hosting

Host privacy-minimized, versioned capability profiles from #966/KPort and FSA inventory evidence. Preserve detected, visible, installed, compatible, verified-usable, unavailable, unsupported, unknown and stale states. Respect host/guest/container visibility. No serial numbers or stable hardware identifiers by default.

### Storage profile hosting

Host immutable, versioned, provenance-bearing descriptions of storage classes, media, capacity, topology, visibility, filesystem/block features, compatibility, health and (where evidenced) performance and durability-related capabilities. Distinguish declared, observed, measured and verified-usable capability; never infer guarantees from names or labels. Preserve units, measurement method, sample window, timestamps and uncertainty.

Storage profiles are descriptive inputs, not a storage manager. FSA retains inventory, provider observations, authorization and execution authority; BDFS retains its storage-operation authority; UAAPI defines the provider-neutral schema and conformance rules. Do not create a second inventory, probe daemon, filesystem driver, provisioner, mount controller, backup engine or storage writer. Exclude serials, WWNs, sensitive raw paths, credentials, encryption keys and secret mount options by default. Formatting, partitioning, mounting, resizing, provisioning, deletion, replication changes and filesystem repair remain outside this scope and require separate authorization at their actual writer boundary.

### RAM storage profile hosting

Host immutable, versioned, provenance-bearing descriptions of volatile memory-backed storage (including explicitly identified RAM-backed filesystem/cache/scratch profiles). Represent volatility, capacity/headroom, allocation/usage, host/guest/container visibility, backing mechanism, filesystem features, pressure/reclaimability/swap/OOM evidence, performance method, TTL/cleanup expectations and freshness. Persistence must be explicitly absent, unknown or evidenced; never imply durability. RAM profiles do not allocate memory or create/mount a RAM filesystem.

### Swap memory and image-source profiles

The Agnostic Swap Memory Engine shares the existing profile and runner lifecycle authorities; it is not a second swap manager or memory allocator. The provider-neutral profile contract is defined by UAAPI's `swap-memory-profile.schema.json` and pinned in the consumer to immutable UAAPI revision `f18a61f880584dbd57dec96d2b1437af1bb902bf` (the current contract/schema/docs/CI revision on the shared UAAPI PR branch).

Swap File and Swap Partition are the only subengines that can describe active swap backings. A file or partition is not considered usable swap merely because it exists: filesystem/partition compatibility, swap signature/format state, availability, activation state, freshness and evidence must be checked by the owning FSA/BDFS observation path.

RomFS and TarBall are read-only image-source subengines, not swap backings. RomFS is immutable/read-only; a TarBall is an archive source whose validation, decompression, extraction and staging are separate operations. Neither may claim active swap or be implicitly converted into swap. They may only be used as source artifacts where a separately specified, supported import/staging capability exists.

FSA's `scripts/swap-memory-profile-validate.py` performs offline inspect/validate only over supplied JSON. It rejects role/type mismatches, stale or unavailable profiles, unsupported swap-file filesystem claims, unverified partition signatures, and authority/implicit-conversion claims. It does not probe hosts, create files, format partitions, activate/deactivate swap, mount images, extract archives, allocate memory, move data or authorize an operation. Synthetic fixtures and tests are under `tests/fixtures/storage/swap-memory/` and `tests/test_swap_memory_profile_validate.py`.

### Explicit non-authority and safety

A schema-valid profile is descriptive evidence, not proof of active availability and never authorization. All future writers must pass the existing operation lifecycle and a fresh operation-scoped FSA #1011 decision at the actual writer boundary. No live swap inspection, swapon/swapoff, swapfile creation, partition formatting, mount, image extraction, conversion, resizing, deletion, data movement or memory-pressure intervention is enabled.

## Evidence and failure semantics

Every operation and occurrence carries stable identity, correlation ID, immutable input revision, status, timestamps, attempt and redacted evidence references. Preserve partial, delayed, unavailable, stale, contradictory, unsupported and unverified outcomes. A green workflow or successful API response alone does not establish a verified postcondition.

Fail closed on stale contract digests, unknown runner identity, missing authorization, duplicate occurrence, invalid profile provenance, unsupported runner capability, quota exhaustion, insufficient capacity/headroom, durability mismatch or incomplete reconciliation.

## Delivery sequence

1. Inventory existing runner, lifecycle, dispatch, registry, architecture, hardware and storage contracts.
2. Pin canonical UAAPI schemas by immutable commit and digest.
3. Register capability engines through #1168/#1175 only after real entrypoints exist.
4. Implement read-only namespace/profile discovery and cron preview.
5. Add deterministic offline fixtures for DST, misfires, duplicate delivery, lease expiry, restart storms, stale profiles, cross-architecture targets, guest visibility, storage classes, RAM volatility/headroom and storage-tier selection/fallback.
6. Exercise the BDFS-native runner with local fixtures only; reconcile evidence through existing FSA lifecycle.
7. Consider live scheduling or persistent services only after separate authorization and production-readiness review.

## Explicit exclusions

No direct workflow dispatch, independent scheduler authority, second runner registry, new hardware/storage detector, automatic service enablement, live host inspection, RAM allocation, tmpfs/ramfs creation, storage provisioning, mounting, data movement, provider mutation, credentials, production namespace mount, deployment, mirror propagation or privileged writer activation is authorized by this proposal.
