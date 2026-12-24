# Incus + BDFS Runner Execution Contract

Status: proposed FSA integration contract; offline/plan-only scope.

This document defines how FSA runner-backed workload stages should compose Incus and BDFS. It does **not** claim that a production runner, BDFS namespace API, or cross-repository runtime adapter is already available.

## Responsibility boundaries

- **FSA** resolves the workload request, applies the existing authorization decision, matches runner/environment capability, pins inputs, coordinates lifecycle, and records evidence. It does not become another scheduler, runner registry, environment registry, or authorization authority.
- **Incus Engine Subsystem (IES)** owns Incus platform integration contracts and component lifecycle behavior. Incus is the compute/execution substrate for eligible container and VM workloads.
- **BDFS** owns Blended Namespace representation, filesystem semantics, workspace composition/materialization, snapshot/export behavior, and any canonical namespace manifest. FSA must consume a BDFS-published contract; it must not define a competing BDFS namespace format.
- **Forge CI** remains an event and orchestration/control plane where useful. A hosted CI job may request an approved Incus-backed execution, but the workload itself should run in the declared Incus environment.

## Evidence-based integration findings

The BDFS repository currently documents:
- an Incus profile for BDFS integration-test containers;
- an Incus-backed custom GitLab runner setup using executor scripts;
- IncusOS workspace/export/import integration;
- Btrfs and DwarFS composition into a unified namespace.

The checked-in `ci/runner-config.toml` also contains a Docker executor example with privileged mode and Docker socket access, while `ci/runner-host-setup.md` describes a custom Incus executor. These are different execution models. Treat the TOML as a legacy/example configuration until BDFS maintainers reconcile it; do not copy it into FSA or infer that every BDFS runner already uses Incus.

The currently visible BDFS filesystem-hierarchy-profile schema describes target rootfs path policy, not a general runner workspace/namespace manifest. The IncusOS integration demonstrates image/workspace operations, but it is not by itself a stable FSA runner API. Therefore the first FSA adapter must remain an interface boundary with fake fixtures until BDFS publishes or confirms the exact workspace/namespace contract.

IES documents Incus as its common engine and keeps platform component implementations in their own repositories. FSA should consume that ownership model rather than vendoring Incus lifecycle logic.

## Workload classification

Every runner-related engine/workflow must be inventoried and classified as one of:

1. **Incus + BDFS workload** — build, test, packaging, agent, or other workload requiring a controlled execution environment and BDFS workspace/artifact context.
2. **CI orchestration only** — event intake, job fan-out, provider callback, workflow coordination, or status reporting. It may stay on hosted CI if no workload payload executes there.
3. **Read-only control plane** — inventory, capacity observation, planning, status, and evidence aggregation.
4. **Explicit exception** — unsupported or unsuitable for Incus/BDFS, with owner, rationale, scope, and review date.

Do not force tiny control-plane operations into Incus. Do not classify a job as orchestration-only if it checks out and executes repository-controlled build/test/agent code.

## Proposed execution profile

The FSA profile schema at `schema/incus-bdfs-execution-profile.schema.json` is a coordination envelope, not a replacement for the IES/AIE target descriptor or BDFS's canonical manifest. It pins:

- workload and profile identity/version;
- source repository, ref, commit, and tree;
- the canonical IES/AIE target-descriptor reference and digest, plus the selected provider identity. IES/AIE owns target requirements, execution mode, image-format negotiation, resource bounds, capability matching, and lifecycle semantics; FSA must not define a second target descriptor or lifecycle state machine;
- the BDFS namespace contract identifier/version, namespace reference, manifest digest, workspace mode, and immutable input references. BDFS owns the actual manifest and workspace semantics;
- an FSA runner trust class and bounded lease request, coordinated through #1015 rather than a new scheduler or lease authority;
- plan-only default and explicit authorization reference (identifier only; never credentials). Execution admission remains governed by #1011.

A concrete AIE target descriptor and BDFS manifest must be obtained from their canonical owners and validated by their respective contracts. The FSA envelope carries references and digests; it must not synthesize their internal fields.
## Lifecycle and result evidence

The orchestrator should distinguish these states:

`planned → eligible → allocated → started → completed | failed | cancelled`

Cleanup is a separate lifecycle dimension: `not_required`, `pending`, `complete`, or `failed`. A workload is not fully reconciled until cleanup is complete or an explicit cleanup exception is recorded.

Each result should link the exact profile digest, source pins, Incus instance/image/profile identities, BDFS namespace/manifest identities, operation ID, timestamps, exit status, artifact digests, and cleanup evidence. Never put provider credentials or secret values in the profile or result.

## Offline end-to-end pilot

The first pilot must reuse the canonical IES/AIE and BDFS contracts with synthetic fixtures only:

1. validate the FSA envelope and immutable source pins;
2. invoke the canonical IES/AIE target validator and side-effect-free planner against a synthetic provider-capability manifest;
3. resolve a synthetic BDFS namespace/manifest reference through a BDFS-owned fixture contract;
4. exercise the shared IES/AIE lifecycle conformance fake rather than implementing a second Incus lifecycle simulator in FSA;
5. verify FSA job/runner correlation, authorization denial, stale pins, unsupported capabilities, bounded lease handling, timeout, partial failure, and cleanup-pending evidence;
6. verify that FSA records BDFS namespace and artifact digests without interpreting or rewriting BDFS manifest internals.

No real host provisioning, Incus mutation, BDFS mount/materialization/write, workflow dispatch, credential change, production activation, release, deployment, merge, or mirror propagation is part of this phase.

## FSA integration ownership

- #1011 remains the sole authorization authority.
- #905 owns provider-neutral credentials and forge/provider adapters.
- #1015 owns runner lifecycle, capacity, health, and leases.
- #1014 owns shared worktree lifecycle.
- #1021 owns local build/test stage orchestration.
- #1171 owns AI harness/per-agent runner profiles.
- #1192 owns the bootstrap/runtime/component/hardware capability foundation.
- #1199 owns FSA orchestration of BDFS vendor/userspace/environment integration.
- #1581 owns environment discovery, matching, and readiness.
- IES/AIE (IES PRs #19–23; tracked by IES #24) owns the shared Incus target descriptor, provider capability planner, lifecycle conformance and cleanup semantics. FSA consumes these contracts; it does not duplicate them.
- BDFS #108 and BDFS PR #223 own the verified artifact/namespace feeder and BDFS-specific adapter boundary; FSA consumes their versioned manifest and workspace references.
- #1168 remains the sole engine registry; #1175 remains the workflow-binding authority.
- #1655 coordinates this cross-cutting Incus + BDFS runner integration.

## Acceptance criteria

- A complete, evidence-backed runner/workflow inventory has one of the four classifications above.
- All eligible workload profiles reference Incus and BDFS contracts without duplicating their semantics.
- The plan-only and fake-adapter path is deterministic and covers success and failure/reconciliation cases.
- No existing workflow is replaced until parity, rollback, and independent review are demonstrated.
- Real execution is enabled only after canonical IES/BDFS interfaces, platform capability, the relevant #1011 authorization, and independent review are established.


## Canonical cross-repository contract reuse (2026-12-24)

The FSA coordination envelope now references, rather than reimplements, the existing shared contracts:

- **IES/AIE:** [IES PR #19](https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem/pull/19) owns the target descriptor, schema, validator and side-effect-free provider capability planner. [IES PRs #20–23](https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem/pulls) add lifecycle fake, restart/checkpoint, checkpoint validation, and cleanup-failure conformance. These remain draft/unmerged; their fake provider is not a live Incus service.
- **BDFS:** [BDFS #108](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/issues/108) tracks the verified IES-to-BDFS artifact feeder and namespace/image handoff. [BDFS PR #223](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/pull/223) documents the adapter boundary but does not yet implement the complete workspace/image handoff.
- **FSA:** [FSA PR #1371](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1371) remains the AIE architecture/adapter boundary. FSA #1655 coordinates runner workflow adoption. FSA binds the immutable job/source identity to the IES/AIE target reference and BDFS namespace/manifest reference, then routes eligible jobs through the canonical #1011, #1015, #1168 and #1175 authorities.

The FSA schema intentionally contains no second Incus target schema, image selection algorithm, resource capability planner, or lifecycle state machine. The next implementation step is adapter conformance across the existing IES and BDFS drafts, not a parallel FSA implementation.
