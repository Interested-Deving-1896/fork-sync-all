# Agnostic Self-Managed Runner Engine

## Status

Architecture proposal and implementation contract. This document does not provision,
register, enable, or route any live runner. Provider activation remains an explicit
operator action after offline validation and independent review.

## Purpose

Provide FSA with a provider-neutral control plane for self-managed CI runner capacity.
The engine should make runner capacity discoverable, allocatable, observable, and
reconcilable without binding FSA's core to GitHub Actions, GitLab CI, Incus, or a
particular infrastructure vendor.

The first production-oriented adapter target is GitLab, because the current
`openos-project/ops/fork-sync-all` pipeline is blocked by exhausted GitLab.com
instance-runner compute minutes. A self-managed runner can avoid that instance-runner
compute-minute charge, subject to the host's own compute, storage, network, and
maintenance costs. It does not make execution free.

## Engine boundaries

### Agnostic Self-Managed Runner Engine (core)

Owns the common contract and policy:

- discover configured runner pools and report their observed state;
- model capacity, concurrency, labels/tags, supported architectures, and capabilities;
- request, provision, register, drain, pause, resume, and retire capacity through
  explicitly enabled provider adapters;
- reconcile desired and observed state idempotently;
- report queue pressure, utilization, health, job outcomes, and estimated host cost;
- expose plan, validate, status, and reconcile operations;
- maintain a provider-neutral audit record for every requested state transition.

The core must not assume a particular CI provider, executor, cloud, hypervisor, or
Linux distribution. Provider-specific behavior belongs in adapters.

### Provider adapters

Initial adapter boundaries:

1. **GitLab Runner adapter** — GitLab project/group/instance runner discovery,
   registration lifecycle, runner tags, job routing, and job/pipeline status.
2. **GitHub Actions runner adapter** — a later adapter for GitHub self-hosted
   runners and runner groups.
3. **Forge/provider adapters** — future implementations only when they can satisfy
   the same contract and test suite.

### Compute/executor adapters

Compute and job execution are separate from CI-provider registration:

- **Incus executor** — ephemeral Incus containers or VMs for individual jobs.
- **Static host executor** — operator-managed persistent runner hosts where suitable.
- **Cloud/remote executor** — optional provider-managed compute, with cost and
  lifecycle semantics declared by that adapter.

A GitLab adapter must not hard-code Incus. An Incus executor must not hard-code
GitLab. The engine composes one CI-provider adapter with one compute/executor
adapter.

## Lifecycle contract

A pool follows the normalized states:

`declared → planned → provisioned → registered → ready → busy → draining → retired`

Exceptional states are `degraded`, `paused`, and `failed`. Every transition must
be idempotent and carry a reason, timestamp, provider identity, and correlation ID.
A failed provision or registration must not be represented as ready capacity.

Required operations:

| Operation | Meaning |
|---|---|
| `discover` | Read configured and observed pools/runners; no writes |
| `plan` | Calculate proposed capacity and routing changes; no writes |
| `validate` | Check configuration, adapter support, prerequisites, and policy |
| `status` | Report runner, pool, queue, and capacity health |
| `provision` | Request compute capacity through an enabled executor adapter |
| `register` | Register a runner with the selected CI provider |
| `drain` | Stop new job assignment and wait for active jobs to finish |
| `pause` / `resume` | Change pool admission state |
| `reconcile` | Bring observed state toward declared state, within explicit policy |
| `retire` | Deregister and release runner capacity after drain |
| `estimate` | Estimate capacity, host resource use, and provider charges |

Read-only operations are the default. Mutating operations require an explicitly
enabled adapter and a separately supplied operator authorization. No engine action
may silently change a shared-runner setting, purchase compute minutes, alter a
subscription, create infrastructure, or activate a production pool.

## Pool configuration model

The eventual machine-readable configuration should describe, at minimum:

- stable pool ID and enabled/disabled state (disabled by default);
- CI provider and provider scope (project, group, or instance);
- executor and compute backend;
- runner tags/labels and protected/unprotected job eligibility;
- architecture, operating system, image, and declared capabilities;
- minimum idle, maximum total, maximum concurrent jobs, and idle timeout;
- allowed project/group namespaces and job classes;
- network, storage, and resource limits;
- cost center, budget ceiling, and quota-avoidance intent;
- secret reference names (never literal token values);
- lifecycle policy, maintenance window, and retention period.

Unknown fields, unsupported capabilities, missing secret references, stale
observations, and limits that cannot be enforced must fail validation rather than
being silently ignored. Secret values must never be committed to the repository,
printed in logs, or passed through job variables.

## GitLab-first integration

The GitLab adapter should support the following progression:

1. **Read-only inventory:** inspect the project/group runner settings, available
   runner pools, tags, online state, and pipeline/job queue state.
2. **Offline planning:** propose a pool for the affected GitLab namespace and
   estimate host capacity and operating cost.
3. **Local validation:** validate the configuration and adapter contract without
   registering a runner or changing project settings.
4. **Operator provisioning:** an administrator provisions an approved host or
   Incus environment and installs the runner software.
5. **Explicit registration:** an administrator supplies a short-lived or scoped
   runner authentication token through a protected local secret mechanism.
6. **Controlled routing:** add runner tags to selected jobs only after the runner
   is online and tested. Keep an intentional fallback policy; do not silently
   route every job to an unverified runner.
7. **Reconciliation and operations:** monitor heartbeats, job completion, idle
   capacity, cleanup, and host health; drain before maintenance or retirement.

The existing quota-blocked pipeline must not be repeatedly retried while the
namespace remains over quota. After a self-managed runner is available, retry only
the selected validation job(s), then expand coverage based on observed results.

## Reuse plan for the GitLab repositories

### `Interested-Deving-1896/fork-sync-all-gitlab`

Treat this repository as the GitLab-side FSA workflow/mirror implementation and
integration surface. The GitLab adapter should be wired to its existing pipeline
conventions and CI templates after its current tree and ownership contracts are
available for inspection. Keep the provider-neutral engine canonical in
`Interested-Deving-1896/fork-sync-all`; do not fork the core contract into a
GitLab-only implementation.

### `Interested-Deving-1896/gitlab-enhanced`

Reuse and integrate existing runner components rather than duplicating them:

- `runtime/incus/runner/` already documents a GitLab custom executor that creates
  an ephemeral Incus container for each job and cleans it up afterward.
- `ci/runners/garm-gitlab/` already documents a pool manager that reacts to
  GitLab job webhooks, provisions Incus containers/VMs, registers runners, and
  reconciles minimum idle and maximum runner counts.
- `abstraction/runner/` defines a backend boundary with Incus and Blacksmith
  implementations, according to the repository architecture documentation.
- `ci/blacksmith/runner/` documents a Blacksmith runner-pool integration.

The preferred division is: FSA owns the provider-neutral policy, contracts,
configuration validation, lifecycle orchestration, and CI integration; GitLab
Enhanced remains the reusable compute/executor and GitLab-specific implementation
source. Before code is moved or duplicated, map package ownership, APIs, licensing,
configuration, and tests. Prefer a versioned API or a narrowly scoped adapter over
copying entire subsystems.

## Quota and capacity behavior

The engine must distinguish:

- GitLab.com instance-runner compute-minute quota;
- self-managed runner capacity, which is not charged against that instance-runner
  compute-minute allowance;
- GitLab API rate limits;
- actual infrastructure and operations costs;
- runner concurrency and queue capacity.

A self-managed runner is not a quota purchase and does not increase the GitLab.com
shared-runner allowance. It provides an alternate execution capacity path. If a
matching self-managed runner is offline or saturated, the engine should report
that condition and defer or use an explicitly approved fallback; it must not
silently trigger paid compute.

## Validation and acceptance criteria

The first implementation is acceptable when:

1. provider-neutral schemas and configuration validation run offline;
2. unit tests cover lifecycle transitions, invalid transitions, idempotency,
   capacity limits, stale observations, and failure recovery;
3. adapter contract tests run against fixtures without live provider writes;
4. GitLab fixtures cover runner inventory, tags, job events, registration state,
   and quota-exhausted pipeline behavior;
5. Incus executor tests verify prepare/run/cleanup behavior using a disposable
   local test environment, without touching production runners;
6. plan mode clearly distinguishes existing capacity, proposed capacity, and
   estimated cost;
7. no runner is registered, provisioned, enabled, or assigned production jobs by
   default;
8. operational documentation explains host prerequisites, maintenance, monitoring,
   rollback, and manual recovery.

## Delivery phases

- **Phase 0 — inventory:** map FSA workflow conventions and the two GitLab
  repositories; record existing runner implementations and ownership.
- **Phase 1 — contract:** define provider-neutral schemas, state model, CLI/API
  behavior, and fixture format.
- **Phase 2 — offline core:** implement discovery/planning/validation/status against
  fixtures; no live writes.
- **Phase 3 — GitLab adapter:** implement read-only inventory and fixture-backed
  contract tests.
- **Phase 4 — executor integration:** integrate the existing Incus/GARM work through
  a stable adapter boundary; test locally.
- **Phase 5 — operator deployment:** document and prepare a host-side installation
  path. Deployment, runner registration, live job routing, and production activation
  remain separate operator-authorized steps.
- **Phase 6 — GitHub and additional providers:** add further adapters only after
  the shared contract is stable.

## Authorization boundary

This proposal authorizes design and offline-first repository work on a dedicated
feature branch, including documentation, schemas, fixtures, and tests. It does not
authorize merging, default-branch writes, production runner provisioning or
registration, live runner routing, paid compute purchases, subscription changes,
credential rotation, mirror propagation, or deployment. Those actions require
separate explicit authorization and appropriate infrastructure access.
