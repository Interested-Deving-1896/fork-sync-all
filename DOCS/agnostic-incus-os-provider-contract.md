# OS-agnostic Incus image and test providers

## Decision

Agnostic Incus Engine (AIE) image and test providers are operating-system and distribution agnostic. KDE Neon Editions is the first concrete consumer integration and qualification target, not the engine's platform model or a special-case operating-system architecture.

KDE Neon Editions is an edition/build-composition consumer. It supplies declared edition manifests, build intent and validation workloads; it does not replace BDFS environment, userspace or blended-namespace engines. The first integration must use BDFS outputs as its environment source and preserve KIM as the managed guest-operations path.

BDFS environments, userspaces and blended namespaces are the canonical source of execution environments and filesystem composition. AIE consumes their declared outputs and capabilities; it does not create a competing environment manager, package manager, build scheduler, or artifact store.

## Ownership and data flow

`FSA source admission / CI orchestration → BDFS target and environment resolution → BDFS environment + userspace → BDFS blended namespace → AIE Incus image/test provider → Incus workload → evidence and cleanup`

- **FSA** admits immutable source revisions, authenticates CI events, schedules work and collects workflow evidence. FSA does not decide that a target is supported merely because a workflow label requests it.
- **BDFS** resolves target capabilities, selects/builds environments and userspaces, composes blended namespaces, verifies artifacts, and owns workspace/filesystem/artifact semantics.
- **IES** is the cross-platform Incus subsystem architecture and contract registry. It defines shared Incus-facing compatibility and lifecycle integration contracts; component implementations remain in their own repositories.
- **AIE** consumes a BDFS environment/namespace descriptor and maps it to Incus image import/launch/test/export operations through a provider interface. Its Incus lifecycle semantics are shared by FSA and BDFS adapters.
- **Incus** remains the execution/runtime provider. AIE is not a daemon or a replacement for Incus.
- **KIM** remains the managed guest-operations path for KDE Neon Editions; CI/test AIE workloads must not bypass KIM for KDE Neon managed guests.

## Provider-neutral target descriptor

A normalized target descriptor should be versioned and declarative. It should carry, when applicable:

- OS family and operating system identity;
- distribution/vendor, release/version, variant and channel;
- CPU architecture, ABI, endianness and word size;
- libc/runtime and userspace identity;
- kernel requirements and declared host/guest compatibility;
- environment and userspace engine identifiers plus immutable revisions;
- blended-namespace composition identity, source layer identities and integrity digests;
- requested workload class (container, VM, image build, package test, integration test);
- capabilities required and capabilities provided;
- provenance, signatures/verification state and reproducible build metadata.

Fields are optional only where the target genuinely does not define them. Unknown values remain unknown; they must not be guessed from the host, repository name, workflow labels or a distro string. Schema evolution is versioned and rejects unsupported major versions.

## Capability resolution

BDFS resolves each requested target against explicit environment/userspace declarations and available host/runtime capabilities. Results use stable states:

- `native`: execution matches the target architecture/runtime natively;
- `cross-compiled`: artifact was built by a declared cross toolchain; execution still requires a compatible target runner or emulator;
- `emulated`: target execution uses a declared emulator;
- `virtualized`: target executes in a VM with declared host/guest support;
- `unavailable`: potentially supported, but required provider/runner/artifact is not currently available;
- `unsupported`: a required capability or compatible execution path is not implemented or prohibited.

Do not collapse cross-compilation, emulation and virtualization into one state. Record the actual execution mode and its evidence. A request that cannot be resolved must fail or be explicitly skipped with a structured reason; it must never silently run on the host's default OS.

## Environment-to-Incus lifecycle

1. FSA submits an authenticated, immutable source/job identity and a declarative target request.
2. BDFS resolves the target and returns a versioned environment/userspace/namespace descriptor plus verification and provenance evidence.
3. AIE validates the descriptor, image format, digest, trust policy, Incus project, instance type, resource bounds and allow-listed profile. Planning is side-effect free.
4. AIE imports or references the verified image using an immutable fingerprint; mutable aliases are discovery hints only.
5. AIE provisions a unique, lease-bound container or VM in the dedicated disposable project and executes only the declared workload.
6. BDFS handles BDFS-specific workspace, BTRFS/DwarFS/FUSE and artifact operations; FSA handles CI orchestration and workflow reporting.
7. AIE exports requested outputs, records image/instance/operation identities and redacted logs, then cleans up on every exit path. Failed cleanup remains a visible incident/lease for reconciliation.

AIE must not assume that every BDFS environment is directly bootable as an Incus image. BDFS declares supported export/import formats and conversion capabilities. Unsupported combinations are reported, not silently converted.

## Provider interfaces

Keep provider interfaces narrow and composable:

- `EnvironmentResolver`: resolve a target to a BDFS environment/userspace descriptor.
- `NamespaceSource`: obtain a read-only, integrity-verified blended namespace or exported artifact.
- `ImageAdapter`: validate, import, fingerprint, publish/reference and export supported image formats.
- `ExecutionAdapter`: select Incus container/VM execution based on declared capabilities.
- `WorkloadAdapter`: run OS-neutral test plans; distro-specific package managers and test commands live in optional adapters.
- `EvidenceAdapter`: bind source revision, target descriptor, namespace digest, image fingerprint, Incus operation/resource IDs, execution mode and result.
- `CleanupAdapter`: idempotent lease cleanup and orphan reconciliation.

The first consumer adapter is `kde-neon-editions`. It translates explicitly declared edition manifests, build outputs and validation plans into BDFS target requests and AIE workloads. It must not implement a second environment manager, image builder, package manager or Incus client. KDE Neon managed guest operations continue through KIM; AIE is used for isolated CI/build/test workloads and may not bypass KIM for managed guests.

Distribution-specific behavior remains behind optional adapters. Gentoo/Portage logic may later be retained as an optional `gentoo` workload/image adapter, including profile, stage, USE-flag, package and test behavior, but it is no longer the first implementation target. Future Debian, Devuan, Ubuntu, Alpine, Fedora, Arch, Android, Windows, BSD or macOS integrations are admitted only through explicit BDFS/IES capabilities and compatible Incus image/runtime support; listing a platform is not a claim that it is currently executable.

## Security and isolation

- Never accept arbitrary host paths, raw devices, profiles, Incus endpoints, image aliases or resource sizes from untrusted job metadata.
- Mount only declared workspace/cache/artifact paths; never host root by default.
- Use a dedicated disposable Incus project, unique run-scoped names, quotas, expiry leases and idempotent cleanup.
- Keep privileged BTRFS/FUSE and nested-container classes explicitly gated to qualified isolated hosts. Host maintenance remains operator-only.
- Verify image and namespace provenance/integrity before import or execution.
- Keep TLS credentials and CI tokens out of logs, durable instance metadata and exported artifacts.
- No fallback to a default/local or production Incus remote if the disposable provider is unavailable.
- Record cleanup failures honestly and retain redacted evidence for reconciliation.

## Conformance tests

The shared conformance suite should cover schema compatibility, target resolution, unknown capability handling, immutable source/digest binding, native/cross/emulated/virtualized classification, image format negotiation, resource/profile allow-lists, workspace path validation, mock import/launch/execute/export, retries/idempotency, cancellation, lease expiry, controller restart, cleanup failure and secret redaction.

Tests must run against a mock provider by default. Live tests require a separately designated disposable Incus host/project and scoped credentials; no developer default remote or production fallback is permitted.

## Extraction and provenance

KDE Neon Editions is the first consumer integration target. Its edition manifests, build scripts, CI workflows and generated artifacts must be inventoried before adapter implementation. The repository already contains an Incus ISO-builder VM profile and a GARM Incus pool configuration; treat these as existing integration assets to assess and adapt, not as proof that an AIE-compatible disposable lifecycle is already implemented. In particular, review the privileged ISO-builder requirements, warm-runner behavior, resource bounds and job cleanup before connecting them to AIE. Keep edition composition and KDE-specific validation in the KDE Neon Editions repository; keep environment resolution and filesystem composition in BDFS; keep shared Incus lifecycle in AIE; and keep managed guest operations in KIM.

The Gentoo repositories remain optional future source-specific inputs:
- `my-gentoo-incus-scripts`: Gentoo image build/update and Portage/package test behavior;
- `incus-gentoo-github-pullrequest-tester`: PR-triggered Gentoo workload orchestration;
- `gentoo-incus`: Gentoo-specific image and instance integration.

Before extracting code from any source repository, record its immutable commit, license, attribution obligations, dependency versions and test coverage. Keep source-specific logic behind adapters and retain provenance in generated evidence. Do not copy code across repositories merely to create a common directory.

## Implementation order

1. Inventory BDFS environment, userspace and blended-namespace contracts and identify their current source paths/APIs.
2. Inventory KDE Neon Editions manifests, build scripts, workflows, artifact formats, validation behavior and existing Incus/GARM ISO-builder configuration; define its consumer-adapter boundary and identify reusable versus unsafe-to-reuse privileged runner settings.
3. Define the versioned target descriptor and mock conformance fixtures in the shared IES/AIE contract layer.
4. Implement BDFS resolver/namespace adapters using existing engines; no duplicate builders or stores.
5. Implement the KDE Neon Editions adapter against declared BDFS outputs and the mock Incus provider; preserve KIM for managed guest operations.
6. Implement AIE image import/export and workload execution against the mock Incus provider.
7. Wire FSA and BDFS adapters to the same contract and evidence model; add OS/distribution matrix fixtures and run CI-only conformance.
8. Consider Gentoo as an optional later adapter after source/license/dependency review.
9. Qualify live disposable Incus lifecycle only on an explicitly authorized isolated host.

## Current status

This document defines the architecture and implementation contract. It does not claim that all operating systems, image formats or BDFS environment engines are already implemented. Current executable support must be derived from repository code, declared capabilities and passing conformance tests.

## Versioned target-descriptor contract

IES owns the normative versioned target descriptor schema and its
provider-neutral conformance validator. The first schema is
schemas/agnostic-incus-target.schema.json in
Interested-Deving-1896/Incus-Engine-Subsystem. FSA must bind each submitted
descriptor to the immutable repository commit, workflow/job identity and
source digest, then pass it unchanged to BDFS/AIE. FSA must not fork the
schema or infer support from labels, runner architecture or host runtime
presence. Unsupported schema versions and missing provenance fail closed.

## Fail-closed admission against provider capability evidence

IES now owns the version-1 target schema and a side-effect-free planner. FSA
must submit the consumer descriptor unchanged and require a ready decision
from a provider manifest before dispatching an Incus workload. The provider
manifest must bind an environment to an immutable revision and SHA-256
digest; a target request alone is not proof that BDFS can build or export it.

The current BDFS inventory has no general Ubuntu Noble environment builder or
verified Incus VM export path. Its example capability registry is therefore
empty and correctly produces unavailable. FSA must not dispatch the KDE Neon
ISO workload until BDFS publishes a verified matching environment and the
planner returns ready. An unavailable/unsupported/invalid result blocks
provisioning; no default Incus remote or production fallback is permitted.
