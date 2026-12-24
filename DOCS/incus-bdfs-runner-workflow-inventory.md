# Runner / workflow substrate inventory (initial pass)

Parent: [FSA #1655](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1655)  
Contract: [Incus + BDFS Runner Execution Contract](incus-bdfs-runner-execution-contract.md)

This is an evidence-based first-pass inventory of the runner and workflow surfaces identified in the FSA default-branch tree and targeted source inspection. A directory enumeration on 2026-12-24 found **195 workflow files** under `.github/workflows/`. This document is intentionally **not** a claim that all 195 files, every job, or every reusable workflow have been exhaustively classified; subsequent passes must inspect their execution steps and transitive scripts, not just filenames or top-level `runs-on` values.

## Canonical engine/issue ownership

| Surface | Existing owner | Required relationship to Incus + BDFS |
|---|---|---|
| Authorization | #1011 | Must authorize any execution/mutation independently of environment readiness. |
| Provider/runner adapters | #905 | Expose provider-neutral execution adapters; Incus adapter is a backend, not a replacement for forge adapters. |
| Runner lifecycle/capacity/leases | #1015 | Match and lease capacity; distinguish hosted runner slots from Incus instances. |
| Worktrees | #1014 | Allocate task workspaces using BDFS workspace semantics where supported. |
| Local build/test | #1021 | Route eligible build/test stages through shared profiles. |
| AI harness/per-agent profiles | #1171 | Express agent requirements as profile constraints; no second runner registry. |
| Capability foundation | #1192 | Reuse normalized platform/runtime/hardware capabilities. |
| BDFS orchestration | #1199 | Consume BDFS-owned workspace/environment/manifest contracts. |
| Environment discovery/matching | #1581 | Match Incus+BDFS capabilities and report declared/observed/verified evidence distinctly. |
| Engine registry / workflow bindings | #1168 / #1175 | Register and bind only through the canonical authorities. |
| Cross-cutting integration | #1655 | Coordinate this migration and the evidence matrix. |

## Inspected workflow candidates

| Workflow / component | Observed behavior | Initial classification | Required disposition |
|---|---|---|---|
| `.github/workflows/bdfs-package.yml` | Uses `bdfs-native` runner for real export; hosted runner is intended for dry-run. Detects Incus/Btrfs/DwarFS/OSTree/bootc availability. | Incus + BDFS workload candidate | Replace implicit runner-label trust with a versioned profile and verified Incus/BDFS capability. Do not publish release assets as part of this integration phase. |
| `.github/workflows/bdfs-dev.yml`, `bdfs-dev-btrfs.yml`, `bdfs-dev-dwarfs.yml`, `bdfs-dev-overlay.yml` | BDFS development/build/test workflow family covering filesystem backends and overlays. | Incus + BDFS workload candidates | Inspect each job's actual build/test payload, privilege/device needs, and shared scripts; use separate profiles only where capability requirements differ. |
| `.github/workflows/dwarfs-pack-caller.yml` | Calls packaging/build logic for DwarFS. | Incus + BDFS workload candidate | Trace reusable workflow and packaging payload; retain orchestration in Forge CI. |
| `.github/workflows/hw-detect-ci.yml` | Hardware capability detection in CI. | Read-only control plane / explicit exception | Keep hardware discovery on a suitable host; publish verified capability evidence for Incus profile matching rather than assuming guest visibility. |
| `.github/workflows/opencode.yml` | AI coding-agent workflow. | Incus + BDFS workload candidate | Treat agent code execution as untrusted workload; require isolated Incus profile, BDFS workspace, per-agent limits, and #1011 authorization. |
| `.github/workflows/integrate-shell-tools.yml` | Builds/tests shell tooling integration. | Incus + BDFS workload candidate | Evaluate build/test payload for the shared offline profile; keep repo orchestration separate. |
| `.github/workflows/build-selfhosted.yml` | Full kernel build on self-hosted runner labels `self-hosted` plus architecture; installs dependencies and produces packages. | Incus + BDFS workload candidate | Move build payload to an Incus container/VM with BDFS workspace/artifact context after toolchain, resource, architecture, and device requirements are validated. |
| `.github/workflows/build-x86.yml` | Kernel build/test on hosted Ubuntu runner. | Incus + BDFS workload candidate | Evaluate same profile path; preserve hosted orchestration and compare parity before migration. |
| `.github/workflows/build-arm64.yml` | Kernel build/test on hosted ARM64 runner. | Incus + BDFS workload candidate | Require verified ARM64 Incus host/guest support and BDFS contract compatibility; otherwise record an explicit exception. |
| `.github/workflows/runner-status.yml` | Read-only queue/capacity observation with a capacity snapshot refresh. | Read-only control plane | Keep lightweight; do not run observation itself inside an Incus workload. Any state write remains separately governed by existing ownership. |
| `scripts/runner-status.sh`, `scripts/forge-capacity-observe.py`, `scripts/forge-capacity-manager.py` | Runner/queue observation and capacity normalization. | Read-only control plane / lifecycle input | Feed #1015 and #1581; do not create a parallel scheduler or capacity registry. |
| `scripts/flush-sentinel.sh` and `critical-deploy*.yml` | Sentinel/keepalive slot holding and protected workflow coordination; other operations include queue mutation. | CI orchestration / lifecycle control plane | Reuse #1015 leases; keep queue mutation separate and independently authorized. Only actual build/test payloads move into Incus+BDFS. |
| `.github/workflows/devcontainer-sdk.yml` | Validates, builds, smoke-tests, and can publish OCI devcontainer images on hosted runners. | Incus + BDFS workload candidate; publish stage separately gated | Keep validation/control steps light; pilot build/smoke-test payload in Incus+BDFS. Do not publish images as part of this phase. |
| `.github/workflows/docker-to-incus.yml` | Hosted workflow scans repositories and generates/commits Incus config files. | CI orchestration / repository-maintenance workload | It is not itself an Incus workload. Any downstream image build/test is classified separately. |
| `.github/workflows/build.yml` (FSA repository) | Build/test jobs use hosted Ubuntu plus an Arch Linux job container. | Incus + BDFS workload candidate | Test equivalent Incus guest profile and BDFS workspace; retain current path until parity is proven. |
| `fsa-api/core/adapters/bdfs/{status,import,export}.sh` | BDFS API adapter surfaces, including backend detection and import/export requests. | Control-plane adapter; import/export may initiate workload actions | Reuse #1199 and BDFS-owned contracts; adapter availability is not proof that a namespace is mounted or verified. |

## External contract evidence and unresolved items

- IES README describes Incus as its common engine and assigns component implementations to their own repositories. The subsystem registry is in `Incus-Engine-Subsystem/components.yml`.
- BDFS README describes Btrfs subvolumes/snapshots and DwarFS images composed into a unified namespace, with IncusOS and devcontainer integrations.
- BDFS `ci/incus-profile-bdfs.yaml` is a privileged integration-test profile. Its use must be reviewed against the exact test requirements; it is not a default profile for general builds.
- BDFS `ci/runner-host-setup.md` documents a custom Incus executor. BDFS `ci/runner-config.toml` instead shows a privileged Docker executor and Docker socket mount. BDFS maintainers need to reconcile these as separate/legacy examples before FSA treats either as canonical.
- The visible BDFS `filesystem-hierarchy-profile.schema.json` governs installed target RootFS path policy. It is not a general runner namespace/workspace manifest. The canonical BDFS manifest reference/version/digest contract remains to be confirmed by BDFS.
- FSA's existing BDFS API adapters detect supported backends but do not prove that a particular runner has allocated an Incus instance or materialized a BDFS namespace.

## Next inventory pass

1. Enumerate every workflow job's `runs-on`, `container`, services, reusable workflow calls, and scripts that execute repository-controlled code.
2. Trace called scripts and reusable workflows to distinguish workload execution from orchestration and control-plane operations.
3. Include GitLab runner configuration and cross-repository runner/agent engines, not only FSA's GitHub Actions workflows.
4. Record evidence links, owning issue/repository, profile requirements, and any explicit exception for every row.
5. Update this matrix only when source inspection supports the classification. No workflow should be migrated or disabled based solely on this first-pass inventory.


## Cross-repository contract dependencies (not duplicated in FSA)

| Contract | Canonical owner / current work | FSA consumption boundary |
|---|---|---|
| AIE target descriptor, provider capability manifest, side-effect-free target planner, lifecycle conformance | IES #24; IES PRs #19–23 (draft/unmerged) | Bind the immutable job/source identity to the IES target descriptor reference/digest. Reuse AIE planning and lifecycle semantics; do not add a second target schema, provider planner, or lifecycle state machine. |
| BDFS environment, blended namespace, artifact manifest and verified Incus image/workspace feeder | BDFS #108; BDFS PR #223 (draft/unmerged); BDFS #74 source/artifact builder | Consume BDFS-owned namespace/manifest/artifact references and digests. Do not synthesize BDFS manifest internals or treat an import/export adapter as proof of a mounted workspace. |
| FSA event admission, runner placement/lifecycle, authorization and workflow binding | FSA #1011, #1015, #1168, #1175; FSA PR #1371; parent #1655 | Correlate forge job identity and source pins, apply the canonical authorization gate, select the declared runner class, coordinate bounded leases, and bind workflow jobs through the canonical registry/binding authority. |

All referenced cross-repository PRs remain draft/unmerged at the time of this inventory. The AIE lifecycle work currently uses a conformance fake only; no live Incus provider or authorized disposable host/project is available in the inspected IES issue #24. Therefore the FSA profile is a reference envelope only and does not claim execution readiness.
