# BDFS-Native Runner Engine

## Purpose
A reusable FSA execution capability that asks a forge/provider for a runner backed by a verified BDFS image first. Only when the provider explicitly reports the requested image-backed capability unsupported or unavailable may FSA consider an Incus VM, and only when the operation policy explicitly permits fallback.

This is not a second scheduler, dispatcher, authorization authority, image builder or VM runtime.

## Ownership
- **BDFS** owns bootable guest images, artifact manifests, immutable source identity, digest, provenance/attestation, OS/architecture, boot requirements, compatibility and artifact intake/export semantics.
- **Incus** owns VM/container runtime behavior, image import, instance lifecycle, host/remote endpoint capability and cleanup.
- **FSA** owns provider negotiation, runner profiles, placement plans, leases, provider adapters, lifecycle coordination, authorization integration, workflow correlation and independent read-back.
- **Provider adapters** report native-image capability and evidence; provider acceptance/rejection is not authorization.

The FSA profile schema is an execution request, not a replacement for BDFS's authoritative artifact manifest or Incus runtime configuration.

## BDFS storage composition inside a runner

The runner consumes BDFS storage capabilities as a composed guest filesystem, not as three competing runner formats.

### 1. DwarFS: immutable root and archive tier
- Use a verified, digest-pinned DwarFS image as the read-only lower/root content where the selected guest boot design and DwarFS mount implementation support it.
- DwarFS is suitable for immutable OS/toolchain/application trees, reusable base content and archived snapshots.
- A DwarFS image or DwarFS-backed archive partition is not, by itself, a bootable VM disk. The bootable guest artifact must separately provide firmware/bootloader, kernel, initramfs/early userspace and boot metadata, or package the DwarFS root as a lower layer within a separately verified bootable disk.
- Treat DwarFS export/import as an artifact transformation: verify source-tree fidelity, metadata, digest and provenance before making the image eligible for runner use.

### 2. Btrfs: writable execution and image-store tier
- Prefer a disposable Btrfs subvolume as the writable upper/workspace for each runner lease. It provides CoW snapshots, rollback/test fixtures and efficient workspace cloning where policy allows.
- Route writes to the Btrfs upper layer; copy up lower-layer files before modification. Never write into the immutable DwarFS source.
- A Btrfs-backed partition is the image-store/container tier for .dwarfs files; it can add Btrfs checksumming and snapshots around the image collection. It is distinct from the writable Btrfs upper subvolume used by the guest.
- A DwarFS-backed partition is the archive tier: Btrfs subvolumes/snapshots are serialized as compressed DwarFS images. It is appropriate for read-mostly, retained or distributable snapshots, not as a writable live upper.
- If Btrfs is unavailable, tmpfs may be used only when the profile explicitly allows a non-persistent scratch upper and workload capacity/durability requirements permit it. Do not silently substitute a generic writable host directory.

### 3. BDFS Blended/Unified Namespace Core Backend
- Present the read-only DwarFS lower layer(s) and writable Btrfs upper layer through the BDFS blended namespace; preserve copy-up, whiteout, metadata, ACL/xattr and path-resolution semantics.
- The existing repository describes both a kernel bdfs_blend backend and a userspace fuse-overlayfs path. FSA should negotiate and record the selected backend and its verified capabilities; it must not assume the kernel module is available on every provider/guest.
- The unified namespace is the guest-visible filesystem view. It is not a new storage format, artifact builder, bootloader, or replacement for Btrfs/DwarFS. BDFS owns filesystem semantics and storage lifecycle; FSA owns runner placement, lease, authorization integration and independent task verification; Incus owns VM/container lifecycle.
- Require a versioned BDFS storage manifest that binds layer roles, filesystem/backend versions, mount options, copy-up policy, snapshot/retention policy, architecture, image digest, provenance and compatibility evidence. Do not infer compatibility merely because a mount command or module load succeeds.

### 4. Runner lifecycle and isolation
- Create a fresh writable upper/workspace per lease; never share a mutable upper between unrelated or untrusted workloads.
- Snapshot/export only after quiescing or using a documented consistent-snapshot procedure. Tag every snapshot with workload, lease, source image digest and provenance.
- Keep credentials, private signing keys and reusable bootstrap tokens out of DwarFS images, Btrfs layers, snapshots, send streams, caches and exported artifacts. Btrfs CoW snapshots and send/receive can preserve deleted data.
- Cleanup must independently verify unmount, subvolume disposal/retention policy, cache handling and lease reconciliation. Deletion is not proof of secure erasure.

### 5. Required validation before runner use
- Validate the BDFS manifest and immutable digest, guest boot chain, DwarFS lower image, Btrfs upper capabilities and namespace backend as separate but linked components.
- Test copy-up/whiteout, file type and metadata fidelity, ACLs/xattrs, hardlinks/symlinks, permissions, concurrent reads/writes, crash/interruption recovery, snapshot consistency and clean teardown.
- Test both kernel and userspace namespace paths where supported; record explicit unsupported capability rather than silently changing semantics.
- Benchmark compression ratio, startup/mount time, cache and memory use, random/sequential I/O, write amplification and task duration. Do not assume DwarFS compression improves every workload.
- Keep all initial validation offline/virtualized. No live host partition changes, Incus VM launch/import, provider workflow dispatch, device flashing or publication is included in this contract phase.


## Kernel selection inside BDFS-native runner guests

The runner profile references (but does not replace or duplicate) the authoritative BDFS tri-kernel manifest in [BDFS #146](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/issues/146).

The required priority is:

1. **Primary/default:** [Liqxanmod](https://github.com/Interested-Deving-1896/liqxanmod)
2. **Fallback 1:** [Liquorix Unified Kernel](https://github.com/Interested-Deving-1896/liquorix-unified-kernel)
3. **Fallback 2:** [XanMod Unified Kernel](https://github.com/Interested-Deving-1896/xanmod-unified-kernel)

BDFS owns the versioned kernel manifest, package/boot lifecycle policy and compatibility evidence. FSA consumes that manifest when planning a bootable guest image; it must not maintain a competing kernel registry or infer kernel identity from filenames. Each kernel remains an independently built and packaged family. The runner must verify the exact source revision, package digest, architecture, kernel ABI, matching headers, initramfs, module/signature constraints and BDFS Btrfs/DwarFS/blended-namespace compatibility for the exact artifact.

The ordered list is a preference and recovery policy, not permission to install kernels or rewrite boot state. A fallback is eligible only after bootloader/platform evidence confirms the preceding boot attempt failed and the fallback artifact has independently passed compatibility checks. A build failure, missing artifact, provider denial, timeout or absent application heartbeat is not proof of a failed boot and must not trigger an automatic kernel switch. Preserve the existing known-good distro/recovery entry outside the tri-kernel sequence.

The profile remains `draft` until BDFS #146's manifest and all three providers expose immutable, verified package artifacts. `controlled-execution` is rejected unless the referenced BDFS manifest is marked verified and pinned by immutable revision and SHA-256 digest. This contract does not install a kernel, change the guest bootloader, import an Incus image or launch a VM.

## LinuxBoot-first boot capability for native runners

The runner profile references (but does not replace or duplicate) the authoritative BDFS boot manifest. The preferred boot path is LinuxBoot **when the exact firmware target, architecture, virtual platform and bootable guest artifact have been qualified**. LinuxBoot is a firmware-stage Linux kernel plus initramfs/userspace; it is not the production OS kernel and is not a replacement for the BDFS root assembly or the tri-kernel policy.

### Boot-stage ownership and handoff

1. Platform firmware performs board/platform initialization. LinuxBoot does not remove the need for the underlying platform firmware.
2. A qualified LinuxBoot payload runs at its declared integration point (for this contract, UEFI DXE or a coreboot payload) with a digest-pinned LinuxBoot kernel and u-root initramfs.
3. The LinuxBoot userspace verifies the BDFS boot manifest and exact production-kernel artifact, then performs a verified kexec handoff.
4. The production OS kernel is selected through the existing BDFS tri-kernel manifest: Liqxanmod primary, Liquorix Unified Kernel fallback 1, XanMod Unified Kernel fallback 2. This is a distinct policy from the LinuxBoot firmware kernel.
5. The selected production kernel/initramfs boots the guest and assembles the BDFS root: immutable DwarFS lower, disposable writable Btrfs upper, and the verified BDFS blended namespace.

### Capability negotiation

- Treat LinuxBoot as the preferred boot capability, not an unconditional assumption. Require fresh, target-specific evidence for architecture, firmware integration point, virtual/physical platform, LinuxBoot payload identity, required drivers, storage visibility, Secure Boot/measured-boot behavior where applicable, and verified-kexec support.
- Provider-native runners may be reported as LinuxBoot-backed only when the provider exposes and verifies the required firmware/payload configuration. A provider-controlled opaque firmware path is not LinuxBoot support.
- If LinuxBoot is explicitly unsupported or unavailable, the platform-native OS boot path (for example GRUB (BIOS/UEFI), systemd-boot, or EFI-stub where supported) may be planned only when the exact platform compatibility is verified and policy explicitly permits it. Preserve the known-good recovery entry.
- Unknown, stale, ambiguous or merely inferred capability is not support. Stop/defer rather than claiming LinuxBoot or silently changing the boot path.
- Provider permission denial always stops. Neither the native boot fallback nor Incus may bypass provider authorization or policy denial. Incus remains the existing second-stage runner-placement fallback and still requires explicit policy allow and verified virtualization capability.
- The runner contract does not flash ROMs, write SPI flash, change host firmware, alter host EFI/NVRAM entries, or mutate physical boot state. Physical firmware deployment is a separate, explicitly approved and independently verified operation.

### LinuxBoot artifact and security requirements

- Pin the LinuxBoot firmware payload, firmware build source revision, LinuxBoot kernel, u-root initramfs and provenance by immutable identity and digest. The firmware payload is a distinct artifact from the production OS kernel and from the bootable VM disk.
- Use u-root as the initial runner-oriented LinuxBoot userspace. Other initramfs implementations require a separately reviewed profile and evidence; do not assume all LinuxBoot implementations have identical features.
- Verify signatures and hashes before selecting a production kernel. Bind the selected kernel, initramfs, command line, root identity and BDFS manifest to the same boot decision.
- Do not use a network boot source as an implicit trust anchor. Network access, if later enabled, must be explicitly allowlisted and the retrieved artifacts independently verified.
- Keep LinuxBoot firmware, initramfs and BDFS runner images free of credentials, signing keys and reusable bootstrap secrets.
- Fail closed on missing/invalid signatures, digest mismatch, unsupported firmware target, missing storage driver, incompatible architecture, or unverifiable boot-attempt state.
- Keep the existing known-good OS recovery entry outside the tri-kernel sequence. Kernel fallback remains limited to independently evidenced failed boots; build failures, provider denial, timeouts or missing application heartbeats are not boot-failure evidence.

### LinuxBoot offline validation

- Validate LinuxBoot firmware manifest schema, immutable source revision, digest, target, architecture and provenance.
- Exercise the LinuxBoot payload and u-root handoff under QEMU/OVMF or a supported coreboot emulation before any physical target.
- Test LinuxBoot selection and verified kexec for each of the three production-kernel artifacts, then test BDFS DwarFS/Btrfs/blended-root assembly.
- Inject bad signatures, wrong digests, missing firmware drivers, unsupported targets, failed kexec and interrupted boot attempts; prove fail-closed behavior and recovery-entry preservation.
- Record platform-specific Secure Boot and measured-boot limitations rather than claiming universal coverage.
- No physical firmware flashing, host EFI/NVRAM changes, Incus VM launch, provider workflow dispatch, publication or deployment is included in this offline contract phase.

The initial profile uses a fixture-only LinuxBoot artifact identity and remains in `draft`. Controlled execution requires both the BDFS LinuxBoot manifest and BDFS tri-kernel manifest to be verified and pinned. This contract does not imply that any current provider or host is LinuxBoot-capable.

## Ask-first / ask-second
1. Resolve engine execution contract, trust boundary, target architecture and resource envelope.
2. Verify immutable BDFS artifact identity, SHA-256 digest, provenance, artifact kind/format, OS/architecture and boot compatibility. A container rootfs or DwarFS archive is not automatically a bootable VM disk.
3. Ask the provider adapter about the exact image-backed runner capability; record provider, capability, scope, timestamp, freshness and response evidence.
4. If supported, plan provider-native placement. Execution still passes the existing authorization boundary.
5. If explicitly unsupported/unavailable, consider Incus only when the profile permits it, policy explicitly allows it, and an eligible local/remote endpoint proves architecture, KVM/nested virtualization and resource capability.
6. If provider permission or policy denies the operation, stop. Never reinterpret denial as missing capability or route around provider controls.
7. If capability is unknown, stale or ambiguous, defer/stop; do not infer support or fallback eligibility.
8. Independently read back runner/guest identity and task postconditions; reconcile lease, guest lifecycle and cleanup. Import, launch, registration or dispatch acceptance is not task success.

## Security invariants
- Immutable digest-pinned images; no mutable tag as execution identity.
- No forge credentials, signing keys or long-lived secrets baked into images.
- Short-lived, least-privilege credentials only at a separately authorized execution boundary.
- No host socket, privileged control-plane socket or writable host mount by default.
- Network egress denied by default; exceptions are explicit allowlists.
- Disposable guests have bounded CPU, memory, disk, runtime, network and concurrency.
- Untrusted PR code never shares a privileged persistent runner or credential context.
- Both paths share the same workload, image, trust, lease and verification contract.
- No silent privileged-container fallback if a bootable VM cannot be launched safely.

## Integration boundaries
Reuse #905 provider/runner adapters, #1015 lifecycle/capacity, #1014 worktree/lease, and #1163 Runner Manager/Load Balancing. #1011 remains sole authorization authority. #962 owns discover → plan → authorize → execute → verify → reconcile/report and the success decision. #1136 remains workflow dispatch; #1168/#1175 provide engine capability/workflow management contracts. Reuse BDFS #105/#108; do not duplicate the IncusOS adapter or copy the Incus Engine Subsystem registry. Reuse existing Forge Capacity Governor, Runner Status, queue and quota controls.

## Initial boundary
This phase is schema, fixture, validation and planning only. It does not provision runners, import images, launch VMs, register runners, dispatch protected workflows, change credentials/secrets or provider settings, publish artifacts, alter mirrors or merge code.

## Next stages
1. Add authoritative BDFS VM artifact manifest and offline verifier under BDFS #105/#108.
2. Add FSA provider capability observation and deterministic negotiation planner using existing capacity/runner observations.
3. Add Incus adapter dry-run planning and fixture-based VM compatibility tests.
4. Add authorization-bound execution only through #1011 and lifecycle ownership through #962.
5. Add independent read-back, cleanup and failure-injection tests before any isolated pilot.
6. Pilot one low-risk workload only after separately approved live-operation plan; no automatic fleet-wide migration.

## Credential, Btrfs and signing-key lifecycle

### Never bake secrets into runner images
The BDFS base image and every distributable image layer, Btrfs snapshot, filesystem send stream, build cache and published artifact must be secret-free. Never bake forge credentials, API tokens, passwords, SSH/TLS private keys, encryption keys, long-lived signing keys or reusable bootstrap tokens into an image or its writable overlay.

A writable Btrfs layer is not a security boundary. Btrfs is copy-on-write: snapshots, reflinks, backups and send/receive streams can preserve data that was later overwritten or deleted. Image export and cache reuse can also carry sensitive state forward. Deleting a secret file is not a reliable secure-erasure guarantee on copy-on-write storage.

### Use the existing credential broker
Extend and reuse #905 as the canonical provider-neutral credential broker/injection lifecycle; do not create a second credential registry or a new engine whose purpose is to bake secrets into images. Prefer provider-native workload identity/OIDC and short-lived, narrowly scoped credentials. Resolve and inject a credential just in time, only after #1011 authorization, for the exact workload, provider, target and operation. Bind its expiry/revocation lifecycle to the operation lease, but do not assume runner teardown itself revokes a provider-issued credential.

Keep secret values out of images, overlays, snapshots, send streams, caches, artifacts, workspaces, environment dumps, plans, journals, logs and reports. Read-only verification workers must not inherit writer credentials. Revoke or allow credentials to expire independently of runner cleanup.

### Keep signing keys outside the guest
Prefer a remote signing service or HSM/TPM-backed signer. The runner submits a policy-authorized digest and signing request; the signer enforces key-use policy and returns a signature without exporting the long-lived private key. FSA coordinates the authorized request and records redacted evidence; it does not become the key custodian or a second authorization authority.

If a narrowly scoped ephemeral job key is unavoidable, generate it per job, constrain its purpose and validity, never place it in the image, and revoke/destroy it after use. Do not treat deletion from a Btrfs filesystem as proof that all copies have been erased.

### Appropriate Btrfs use
Btrfs remains valuable for mutable workspaces, non-secret per-instance state, caches and redacted logs. Prefer tmpfs or a short-lived secret mount for unavoidable temporary file-backed secrets. An encrypted per-instance Btrfs subvolume can be defense-in-depth only when its encryption key is held outside the guest and outside the image, snapshot/send/backup behavior is explicitly controlled, and cleanup is verified. Encryption at rest does not make a shared or distributable image safe to contain reusable credentials.

### Required offline tests
- Reject any profile or artifact metadata that declares baked-in credentials, private signing keys or reusable bootstrap secrets.
- Prove that credential values never appear in plans, journals, logs, artifacts, caches or diagnostic output.
- Test denied, expired, wrong-workload, wrong-target and over-scoped credential requests.
- Test TTL expiry and revocation independently of runner/guest teardown.
- Test that read-only verification workers receive no writer credentials.
- Test signer denial, wrong digest/identity/purpose, and signing requests without an authorization decision.
- Test that Btrfs snapshot/send/backup fixtures do not include secret-bearing state and that deletion is never treated as secure erasure.
- Keep all tests offline with fake credential brokers and signers; no live credentials, key creation, key rotation or signing operations.

These requirements are contract/documentation only in this phase. They do not authorize credential creation or rotation, provider configuration changes, live signing, runner provisioning, protected workflow dispatch, artifact publication, mirror writes or merges.
