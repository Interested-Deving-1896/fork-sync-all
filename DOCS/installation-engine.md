# Agnostic Git Repo Installer / Installation Engine

## Purpose

The **Agnostic Git Repo Installer / Installation Engine** is a proposed FSA control-plane engine for planning, validating, and (only after separate authorization) coordinating installation workflows across Git-hosted projects and operating-system targets.

FSA should own the provider-neutral contract, source identity and provenance, compatibility checks, deterministic plans, adapter capability declarations, policy gates, and evidence correlation. The project that owns a package, kernel, image, desktop, or operating-system profile remains authoritative for its native build and installation semantics.

This is a **pending candidate** in the proposed domain-engine manifest on the stacked draft PR for #1168. It is not yet a canonical or operational engine. A small offline request validator and deterministic blocked-plan generator now exist, but there is no live adapter, executor, operational workflow binding, host mutation, or Full Pipeline membership.

## Separate installation classes

The engine must not flatten different kinds of installation into one generic shell command. Each adapter declares exactly which class it supports:

| Class | Meaning | Example adapter candidates |
|---|---|---|
| GitHub release artifact | Select and verify a release asset for the user's OS/CPU/libc and install in user space | [installer/installer](https://github.com/installer/installer), [Interested-Deving-1896/instl](https://github.com/Interested-Deving-1896/instl) |
| Desktop/package selection | Install a declared desktop environment or package set on a supported distribution | [GuiLinuxInstaller](https://github.com/Interested-Deving-1896/GuiLinuxInstaller) |
| Kernel build/install | Build or install a kernel from a pinned source/configuration and record the installed kernel identity | [kernel-installer](https://github.com/Interested-Deving-1896/kernel-installer) |
| OS-specific post-install | Apply idempotent, profile-driven post-install configuration after an OS is already installed | [Architect](https://github.com/Interested-Deving-1896/Architect), [os-postinstall-scripts](https://github.com/Interested-Deving-1896/os-postinstall-scripts) |
| Remote desktop provisioning | Configure a remote desktop service on a supported, already-installed server | [OneClickDesktop](https://github.com/Interested-Deving-1896/OneClickDesktop) |
| Boot transition | Switch to an already-installed kernel without a full reboot, where supported | [linux-kexec](https://github.com/Interested-Deving-1896/linux-kexec) |

A release installer is not a Linux distribution installer. A post-install script is not an OS image writer. A kernel installer is not a general package manager. A kexec helper changes the running boot target; it does not install a kernel. The engine must preserve these distinctions in plans, permissions, risk labels, and result reports.

## Upstream and repository assessment

### Release artifact installers

- **[installer/installer](https://github.com/installer/installer)** describes one-line installation of GitHub releases on Linux, macOS, and Windows. Its README documents OS/CPU/libc asset selection, SHA-256 verification, user-local installation without admin rights, and update/uninstall commands. This is the strongest candidate for a release-artifact adapter, subject to pinned-version and script-inspection policy.
- **[Interested-Deving-1896/instl](https://github.com/Interested-Deving-1896/instl)** is a fork of `installer/installer` and documents server-generated cross-platform installation scripts. Treat it as a compatibility/fork candidate, not a second independent engine. Audit its divergence, maintenance status, script output, and trust boundary before choosing it over the upstream project.

Both tools concern GitHub release assets and generated install scripts; neither by itself qualifies as an installer for BDFS images, Linux distributions, desktop environments, or kernels.

### Desktop, kernel, and post-install tools

- **[GuiLinuxInstaller](https://github.com/Interested-Deving-1896/GuiLinuxInstaller)** is a Bash-based desktop-environment/window-manager installer for Debian and derivatives. Its supported package names and distribution compatibility must be tested against the exact KDE Neon/Ubuntu/Debian base before it is used as an adapter.
- **[kernel-installer](https://github.com/Interested-Deving-1896/kernel-installer)** documents source builds of stable/mainline/long-term Linux kernels for Debian-based systems, root execution, dependency installation, kernel configuration, uninstall, optional kexec, and verified kernel tarballs. Its README says Debian 12 is tested. Do not infer that it already supports Liquorix, XanMod, or Liqxanmod packaging; those require separately qualified source/package profiles, signatures, configuration, and post-install verification.
- **[Architect](https://github.com/Interested-Deving-1896/Architect)** is an Arch Linux post-install setup project intended to run after `archinstall`. It belongs only to an Arch-specific post-install profile, not to Debian/Ubuntu/KDE Neon installation.
- **[os-postinstall-scripts](https://github.com/Interested-Deving-1896/os-postinstall-scripts)** describes cross-platform post-install automation with installer modules, minimal/developer/full profiles, dry-run, dotfiles management, and idempotent execution. It is a promising post-install adapter candidate; FSA must still pin a reviewed revision and verify its current contract and tests.
- **[OneClickDesktop](https://github.com/Interested-Deving-1896/OneClickDesktop)** provisions a remote desktop stack on a freshly installed supported server, with root/sudo and network-service requirements. Its README lists older Ubuntu/Debian baselines and warns about existing web-server conflicts. Treat it as an optional remote-desktop role, not a default desktop or OS installer.
- **[linux-kexec](https://github.com/Interested-Deving-1896/linux-kexec)** selects an already-installed kernel and invokes kexec with root privileges. It is a separately gated boot-transition adapter, never part of the default installation path.

Repository presence or a README description is not proof of current compatibility, security, reproducibility, or suitability. Before enabling an adapter, FSA must inspect its source at an immutable revision, license, maintenance state, dependency and network behavior, privilege use, supported targets, signatures/checksums, and rollback limitations.

## Intended downstream consumers

| Consumer | Intended use | Boundary |
|---|---|---|
| **BDFS** | Consume a qualified BDFS image/artifact installation plan for a declared Incus, VM, disk, or physical target | BDFS remains the owner of image creation, filesystem layout, image format, and artifact qualification. No image writing or destructive disk operation is enabled by this proposal. |
| **Linux Kernel Framework Manager (LKFM)** | Coordinate kernel source/package profiles, installed-kernel inventory, verification, and explicit install/uninstall plans | LKFM remains the kernel-family integration/selection authority. Kernel replacement, bootloader changes, initramfs changes, and reboot require separate authorization. |
| **Liqxanmod** | Provide a dedicated kernel-family profile and adapter qualification | Do not assume generic `kernel-installer` support. Verify source, patches, package provenance, signatures, configuration, and supported architectures. |
| **Liquorix-unified-kernel** | Provide a Liquorix-specific package/source profile and post-install verification | Keep upstream Liquorix packaging semantics authoritative; no substitution with generic mainline build behavior. |
| **Xanmod-unified-kernel** | Provide a XanMod-specific package/source profile and post-install verification | Pin the actual repository/release and verify signatures, dependencies, ABI and rollback path. |
| **kde-neon-editions** | Coordinate KDE Plasma/desktop package selection and optional post-install configuration on a validated Neon base | Use desktop/package adapters only after Neon compatibility testing. `OneClickDesktop` is optional server remote-desktop provisioning; `Architect` is Arch-only; `linux-kexec` is an optional boot-transition tool. |

These are proposed consumer relationships, not current integrations. Each consumer repository needs its own reviewed adapter/profile change and exact-target validation. The FSA PR must not write to those repositories or change their builders as part of this registry proposal.

## Contract and lifecycle

The proposed capability ID is `installation.plan-and-adapter-contract`. Its versioned inputs and outputs are recorded in `config/domain-engine-manifest.json` on the stacked draft PR.

A plan must include:

1. Canonical source repository, immutable revision/release, artifact digest and license/provenance references.
2. Exact target OS/distribution/version, architecture, ABI/libc, boot mode, storage/partition assumptions, and declared prerequisites.
3. Installation class and selected adapter with immutable adapter revision and supported-capability declaration.
4. Privilege requirements, network access, package/repository changes, filesystem writes, reboot/kexec requirements, time/resource bounds, and recovery limitations.
5. Deterministic ordered steps, preconditions, blocked reasons, expected postconditions, and evidence to collect.

The planner is read-only. Any future executor must obtain a fresh #1011 authorization decision bound to the exact target, adapter revision, plan digest, operation, and mutation class. A user must explicitly approve destructive storage changes, package transactions, kernel replacement, bootloader/initramfs changes, remote service exposure, reboot, or kexec. A failed or ambiguous step must stop and report partial state; it must not blindly retry non-idempotent actions.

## Offline planner implementation

The current implementation is deliberately plan-only:

- Request contract: `schemas/installation-request.schema.json` (JSON Schema Draft 2020-12).
- CLI: `python3 scripts/installation-plan.py request.json [--output plan.json]`.
- Tests: `tests/test_installation_plan.py`, included in the repository-wide pytest suite.
- Required pins: full immutable source and adapter commit SHAs, SHA-256 artifact digest, explicit license identifier, target identity, and adapter-declared installation classes.
- Output: deterministic request digest, ordered preflight steps, explicit blocked reasons, `execution_enabled: false`, and `side_effects: none`.

The planner does not fetch the repository or artifact, verify remote bytes/signatures, probe a target, call an adapter, resolve #1011 authorization, or execute any step. It always blocks because no executor exists; a supplied authorization reference is metadata only and is not accepted as an authorization decision. The Validate Config workflow association is validation-only, not an operational binding.

## Full-chain and release-build integration

The planner is included in the repository test suite, so the existing Validate Config test stage exercises it during the Full Chain Flush validation path. The reusable workflow `.github/workflows/installation-engine-build.yml` provides a separate installation-engine build boundary:

- Relevant pull requests run planner and manifest contract tests.
- A deterministic example plan is generated and asserted to remain blocked (`execution_enabled: false`, `side_effects: none`).
- A reproducible source bundle includes the planner, request schema, example request, and engine specification.
- The workflow emits a SHA-256 checksum and source-commit-bound build manifest, then uploads a short-lived Actions artifact.
- `workflow_call` exposes the same build contract for a future reviewed release workflow.

This is a validation/build artifact, not a published GitHub Release. The reusable workflow does not create tags, publish releases, call adapters, or install software. No existing release publisher currently calls it. The protected Full Chain Flush orchestrator remains unchanged because it performs repository synchronization and mirror operations; adding an installation job to its live DAG requires a separately reviewed #1175 binding and explicit governance approval. The engine remains pending and has no operational installation binding.

## Security and non-goals

- No `curl | sh`, `wget | bash`, `iwr | iex`, or equivalent remote script execution as an FSA-managed default. Download, inspect, pin, verify, and execute reviewed artifacts as separate steps.
- No implicit root/sudo, privileged container, host mount, raw disk, bootloader, package-manager, or kernel write access.
- No automatic partitioning, formatting, OS installation, kernel replacement, reboot, or kexec.
- No unpinned branch downloads, mutable action references, unverified release assets, or unbounded network retrieval.
- No credential storage in manifests, command lines, logs, artifacts, or generated README content.
- No automatic writes to BDFS, LKFM, kernel-family, KDE Neon, mirror, or downstream repositories.
- No assumption that a successful command proves installation; verify installed package/artifact/kernel identity and target postconditions.
- No Full Pipeline stage or workflow dispatch until #1168 accepts the registry, #1175 verifies a real workflow binding, and #1011 authorization and independent review requirements are met.

## Delivery sequence

1. Complete the source/license/security/maintenance audit for each proposed adapter at an immutable commit.
2. **Implemented in this proposal:** offline request schema, deterministic blocked-plan generator, and validation tests. A full target compatibility matrix and fake provider/adapter contract tests remain outstanding.
3. Add read-only source/artifact verification and target capability probes with bounded inputs.
4. Integrate one low-risk release-artifact adapter first; do not begin with disk, OS, kernel, or boot mutation.
5. Add per-consumer profiles only in the owning repositories, each with its own PR and target-specific tests.
6. Design an executor only after operation-bound authorization, explicit consent, isolation, rollback/recovery, and exact postcondition verification are independently reviewed.
7. Add an Actions binding only after it actually invokes and verifies supported operations. Until then the registry candidate remains `pending` with a missing workflow binding.

## Current status

This document and the two provisional registry records are proposed on stacked draft PRs based on #1250. An offline-only planner now exists at `scripts/installation-plan.py`, with a versioned request schema and unit tests. The candidate remains pending; its Validate Config association is validation-only, and it has no concrete adapter, executor, target probe, operational workflow binding, or Full Pipeline membership. The canonical #1168 registry and #1175 workflow-binding contracts remain open. No downstream repository was modified and no installation command was run.
