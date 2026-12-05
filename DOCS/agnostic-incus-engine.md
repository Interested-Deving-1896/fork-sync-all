# Agnostic Incus Engine (AIE)

## Purpose

AIE is the provider-neutral Incus lifecycle capability shared by the Fork-Sync-All (FSA) automation plane and the BTRFS+DwarFS Framework (BDFS) runtime plane. It is an engine contract and implementation boundary, not a second Incus daemon and not a replacement for Incus itself.

The intended dependency direction is:

`Incus upstream → AIE core/contracts → FSA adapter and BDFS adapter`

KIM/IES remain the guest-management path for KDE Neon Editions. AIE supplies isolated CI/test infrastructure and reusable Incus lifecycle primitives; it does not bypass KIM for KDE Neon managed guests.

## Existing capabilities found

FSA already contains Incus-related components, but not yet a unified engine:
- `.devcontainer/features/incus/` installs the Incus daemon/client and documents the privileged-runner versus client-only distinction.
- `services/sync-in/start.sh` initializes Incus and launches an OCI container, performs a health check, and captures a generated service token.
- `scripts/docker-to-incus.sh` converts Docker artifacts to Incus/distrobuilder-oriented definitions.
- `fsa-api/core/adapters/bdfs/` recognizes Incus as a BDFS import/status backend.
- `gh-actions-manager` contains a Go Incus client integration that provisions ephemeral GitHub Actions runner VMs from workflow labels.

These are useful building blocks, but they have different ownership and safety assumptions. They should be wired through one contract rather than treated as interchangeable engines.

## Core capability model

The core contract should expose these capability groups:

| Capability | Responsibility |
|---|---|
| Discovery | Detect Incus client/daemon, API version, server identity, projects, supported instance types and storage/network features |
| Connection | Local socket or explicitly configured remote endpoint; TLS client certificate/key and pinned server certificate |
| Planning | Validate a declarative request and produce a no-side-effect plan |
| Provisioning | Create a named project-scoped container or VM from a pinned image fingerprint/alias |
| Configuration | Apply bounded CPU, memory, disk, network, profile and cloud-init settings |
| Lifecycle | Start, stop, wait, inspect, snapshot, export and delete |
| Runner integration | Map CI job labels/metadata to an allow-listed resource profile and ephemeral instance |
| Cleanup | Idempotent teardown, expiry/lease reconciliation, orphan detection and cleanup evidence |
| Evidence | Emit structured operation IDs, resource IDs, timestamps, outcomes and redacted diagnostics |

Adapters may expose only the subset supported by their host and policy. A missing capability must be reported as unsupported, never silently emulated with a broader privilege.

## FSA adapter

FSA owns CI orchestration and GitHub-specific integration:
- Receive authenticated workflow-job events and validate webhook HMAC signatures before acting.
- Derive a normalized job request from repository identity, workflow/job ID, labels and an allow-listed profile.
- Request an ephemeral Incus VM/container through AIE.
- Return runner identity and lifecycle evidence to the workflow controller.
- Reconcile cleanup after success, failure, cancellation, timeout or controller restart.

The existing `gh-actions-manager` implementation is a source of business logic: Incus mTLS connection arguments, project selection, workflow label parsing, image selection, cloud-init runner bootstrap, VM resource sizing, retry and rollback. It must be refactored behind AIE rather than copied wholesale. In particular, validate webhook header shape before indexing, validate all label-derived values against strict allow-lists/ranges, avoid embedding registration tokens in persistent instance config/logs, and guarantee cleanup independently of the ephemeral flag.

## BDFS adapter

BDFS owns host/runtime integration and its CI executor:
- Reuse the existing GitLab Enhanced Incus custom-executor integration and BDFS-specific profile only through an explicit privileged-test policy.
- Keep ordinary build/test jobs unprivileged by default.
- Permit privileged BTRFS/FUSE jobs only on an explicitly designated disposable host/profile with device passthrough and host-kernel-module prerequisites.
- Use AIE for discovery, planning, instance lifecycle, lease tracking and cleanup evidence; retain BDFS-specific workspace, filesystem and artifact logic in BDFS.
- Keep the existing IncusOS import/export integration as a separate image/workspace capability, not as a general host-provisioning shortcut.

The current `ci/incus-profile-bdfs.yaml` grants `security.privileged: true`, nesting, and host `/dev` passthrough. It must never become the default profile or be applied automatically to an arbitrary Incus host.

## Source extraction and provenance

| Source repository | Reusable business logic | Integration target |
|---|---|---|
| [gh-actions-manager](https://github.com/Interested-Deving-1896/gh-actions-manager) | Go Incus client, mTLS, project selection, workflow-job event handling, label-to-resource mapping, ephemeral runner VM bootstrap, retry/rollback | AIE core + FSA adapter |
| [setup-incus](https://github.com/Interested-Deving-1896/setup-incus) | Incus installation/bootstrap and host readiness checks | Host bootstrap provider; opt-in only |
| [incus-gha](https://github.com/Interested-Deving-1896/incus-gha) | GitHub Actions recipes/build helpers | FSA workflow adapter and test fixtures |
| [incus-launch-vm-action](https://github.com/Interested-Deving-1896/incus-launch-vm-action) | Remote instance launch, profile/project/target selection, IP/snapshot outputs, post-job cleanup | FSA action adapter; preserve upstream license/provenance |
| [my-gentoo-incus-scripts](https://github.com/Interested-Deving-1896/my-gentoo-incus-scripts) | Gentoo image build/update, stable/testing selection, VM/container selection, package-target testing | Optional Gentoo image/test provider |
| [incus-gentoo-github-pullrequest-tester](https://github.com/Interested-Deving-1896/incus-gentoo-github-pullrequest-tester) | PR-triggered Gentoo package/build test orchestration | FSA test workload adapter |
| [gentoo-incus](https://github.com/Interested-Deving-1896/gentoo-incus) | Gentoo-specific image and instance integration | Optional Gentoo image provider |

Do not flatten repositories or copy code until each source's actual license, attribution requirements, dependencies, current default-branch tree and test coverage are recorded. The repositories retain their identities and can remain independently maintained.

## Safety and isolation invariants

1. **No implicit host mutation.** Installing/initializing Incus, changing host networking/storage, creating projects/profiles, and starting/stopping the daemon require an explicit host-bootstrap operation and operator authorization.
2. **Fail closed.** No endpoint, project, image, profile, target, resource size or network is inferred from untrusted workflow labels.
3. **Disposable by construction.** CI resources use unique run-scoped names, a dedicated project, bounded quotas, expiry leases and an idempotent cleanup path.
4. **No default privileged execution.** Privileged containers, raw device access, host mounts, nesting and host kernel module changes require a separately approved isolated runner class.
5. **Credential hygiene.** TLS client keys and GitHub/GitLab tokens are secret inputs; runner registration tokens are short-lived, never placed in logs or durable instance metadata, and are revoked/expired.
6. **Remote trust.** Remote Incus requires TLS identity validation and scoped credentials. Never disable certificate verification.
7. **Concurrency control.** Operations are idempotent and serialized per resource; retries must not create duplicate instances.
8. **Cleanup evidence.** Failed cleanup leaves a visible incident/lease record; do not claim a host is clean until server state confirms it.
9. **No production fallback.** If the disposable provider is unavailable, tests fail/skip explicitly; they do not fall back to a user's default Incus remote.

## Initial implementation sequence

1. Contract, source/provenance inventory and safety tests (this document).
2. FSA adapter: discovery + dry-run planning + mocked lifecycle provider.
3. BDFS adapter: reuse existing custom executor through the same lifecycle contract; keep privileged profile gated.
4. Shared conformance tests for validation, naming, quotas, retries, cleanup and evidence.
5. Real disposable-host qualification using an explicitly provisioned isolated Incus server/project.
6. Enable selected CI workloads only after conformance and live lifecycle checks pass.

## Current qualification status

- FSA already has Incus installation/client support and several Incus automation fragments.
- BDFS already has an IncusOS integration and a GitLab Enhanced Incus custom executor/profile path.
- Neither repository currently demonstrates a single provider-neutral AIE contract with complete cross-adapter conformance.
- This document does not authorize or perform Incus host initialization, privileged profile application, remote connection, or resource creation.
- Live qualification remains pending a dedicated disposable Incus host and scoped credentials.

## References

- [Incus documentation](https://linuxcontainers.org/incus/docs/main/)
- [FSA Incus feature](../.devcontainer/features/incus/)
- [FSA BDFS adapter](../fsa-api/core/adapters/bdfs/)
- [BDFS Incus runner setup](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/blob/main/ci/runner-host-setup.md)
- [BDFS IncusOS integration](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/tree/main/integrations/incus-os)

## Contract implementation status (2026-12-05)

The shared contract work is now being developed in the IES repository; this FSA document remains the FSA architecture/adapter boundary, not a duplicate AIE core.

- [IES PR #19](https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem/pull/19) defines the versioned OS-agnostic target descriptor, schema/validator and side-effect-free capability planner.
- [IES PR #20](https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem/pull/20) adds the deterministic in-memory lifecycle conformance fake.
- [IES PR #21](https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem/pull/21) adds restart/checkpoint behavior and secret redaction.
- [IES PR #22](https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem/pull/22) validates checkpoint invariants.
- [IES PR #23](https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem/pull/23) covers cancellation while cleanup is already failed.
- [IES PR #17](https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem/pull/17) and its provider/consumer work define a separate read-only runtime discovery/inspection contract. Do not treat that inspect-only API as the AIE image/test lifecycle API.

All of these are draft, unmerged work. The AIE lifecycle implementation currently exercised is an in-memory fake only; it is not a live Incus provider. This PR remains the FSA architecture slice. FSA webhook/job admission, idempotent runner provisioning, image selection, cleanup and evidence adapters have not been implemented by this document.

The FSA adapter must consume the IES target descriptor and lifecycle semantics without duplicating schemas or state machines. Before wiring existing `gh-actions-manager` business logic, add source/license/dependency provenance, authenticated event validation, strict label-to-profile allowlists, short-lived runner-token handling, and independent cleanup/reconciliation tests. Live tests remain gated on an explicitly designated disposable Incus host/project and scoped credentials.
