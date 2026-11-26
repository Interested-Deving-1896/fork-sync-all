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
