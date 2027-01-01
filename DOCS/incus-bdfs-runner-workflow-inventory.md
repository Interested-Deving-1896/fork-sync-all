# Runner / workflow substrate inventory (initial pass)

Parent: [FSA #1655](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1655)  
Contract: [Incus + BDFS Runner Execution Contract](incus-bdfs-runner-execution-contract.md)

This is an evidence-based first-pass inventory of the runner and workflow surfaces identified in the FSA default-branch tree and targeted source inspection. A directory enumeration on 2026-12-24 found **195 workflow files** under `.github/workflows/`; a fresh default-branch enumeration on 2026-12-26 found **200 workflow files**. The inventory remains incomplete and does not claim all 200 files, every job, or all transitive scripts have been exhaustively classified. A targeted second pass inspected 30 high-relevance workflow files and added job-level execution observations below. This document is still intentionally **not** a claim that all 195 files, every job, or every reusable workflow have been exhaustively classified; the remaining files and all transitive scripts still require review, not just filename or top-level `runs-on` inspection.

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
| `.github/workflows/bdfs-dev.yml`, `bdfs-dev-btrfs.yml`, `bdfs-dev-dwarfs.yml`, `bdfs-dev-overlay.yml` | Manually manage mutable BDFS workspaces on the runner host; the workflows call `scripts/bdfs-dev.sh`, with non-dry-run paths invoking it through `sudo -n`. | Privileged host workspace lifecycle / storage administration, not generic guest build/test jobs | Keep host-side create/drop/mount/commit authority outside general workloads. Redesign as a typed, disposable Incus+BDFS service boundary only after target/namespace contracts, host-path policy, lifecycle authorization and cleanup are qualified. |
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

| `.github/workflows/bdfs-dev.yml`, `bdfs-dev-btrfs.yml`, `bdfs-dev-dwarfs.yml`, `bdfs-dev-overlay.yml` | Four workflows require the `bdfs-native` runner and environment, then call the host workspace manager. The current safety test asserts those labels/environment and script invocation only. | Privileged host workspace lifecycle; runtime substrate unverified | The label/environment assertions do not verify Incus, BDFS namespace materialization, isolation, or runtime identity. Do not claim these workflows already satisfy #1655. |
| `.github/workflows/agent-budget-governor.yml` | Runs budget-governor scripts on hosted Ubuntu. | Read-only/governance control plane | Keep policy/budget decisions in the canonical governance authority; isolate only any actual agent execution payload. |
| `.github/workflows/check-ci.yml`, `check-ooc-ci.yml`, `check-shell-tools-ci.yml` | Query CI status and run status-check scripts on hosted Ubuntu. | Read-only control plane | Keep forge polling/status aggregation outside Incus; any triggered remediation/build is a separately classified action. |
| `.github/workflows/checks.yml`, `ci.yaml` | C++ lint/format and lint/test/validation jobs on hosted Ubuntu. | Incus + BDFS workload candidates | Evaluate build/test payloads against the shared AIE target and BDFS workspace; retain native/hosted paths until parity is demonstrated. |
| `.github/workflows/devcontainer-sdk.yml` | Validates, builds, smoke-tests, and can publish OCI devcontainer images/features to GHCR. | Incus + BDFS build/test candidate; publish stage separately gated | Pilot validation/build/smoke-test payload in the shared environment; GHCR login, push and feature publication remain separate release operations. |
| `.github/workflows/docker-to-incus.yml` | Scans repositories and generates/commits Incus configuration files after mirror events or on schedule. | CI orchestration / repository-maintenance control plane | Do not move repository-maintenance logic into workload guests. Keep writes under existing authorization and workflow-binding gates. |
| `.github/workflows/dwarfs-pack-caller.yml` | Resolves release tags and invokes a reusable DwarFS pack workflow; optional pruning/upload is part of the called release flow. | Packaging workload candidate; release mutation separately gated | Evaluate the pack payload in Incus+BDFS; keep release attachment and original-artifact pruning separately authorized. |
| `.github/workflows/hw-detect-ci.yml` | Runs native amd64/arm64 hardware detection and QEMU i386/riscv64 detection, then validates exported KPort build variables. | Split: host hardware observation exception; build-env validation candidate | Do not assume a guest can report host GPU/NPU/device capabilities. Keep host detection on a suitable host; route portable build-environment tests through AIE/BDFS where equivalent. |
| `.github/workflows/integrate-shell-tools.yml` | Runs shell-tool smoke tests on hosted Ubuntu after scheduled/upstream events. | Incus + BDFS workload candidate | Move the actual smoke-test payload only after required host tools, network policy and artifact inputs are represented in the target descriptor. |
| `.github/workflows/opencode.yml` | Invokes the OpenCode coding agent from issue/PR review comments on hosted Ubuntu; grants OIDC token permission and read permissions. | Isolated AI workload candidate (high-trust review required) | Treat comment text and repository content as untrusted. Require authenticated event admission, least-privilege credentials, disposable Incus isolation, BDFS workspace boundaries and #1011 authorization before enabling execution. |
| `.github/workflows/pipeline-telemetry.yml` | Collects pipeline telemetry through a hosted script. | Read-only control plane | Keep lightweight telemetry collection outside workload guests; redact and retain evidence under existing policy. |
| `.github/workflows/resolve-ci.yml` | Runs CI-target discovery and resolution scripts on hosted Ubuntu. | CI orchestration/control plane | Inspect each resolution branch for rerun/dispatch or repository writes; only the actual remediation build/test payload is an Incus workload. |
| `.github/workflows/sync-agent-prices.yml`, `sync-shell-tools.yml`, `track-agent-costs.yml`, `update-kde-builder-vendor.yml` | Scheduled/manual metadata, dependency or vendor synchronization and cost-recording tasks. | Control-plane / repository-maintenance workflows | Do not force metadata sync into Incus; separately classify any build/test step in the called scripts. |
| `.github/workflows/test-monorepo-import.yml` | Runs monorepo import safety tests on hosted Ubuntu. | Incus + BDFS workload candidate | Run repository-controlled test payload in a disposable workspace; keep workflow event orchestration hosted. |
| `.github/workflows/test-time-format.yml` | Tests time-format helper on Ubuntu, Alpine and macOS. | Split: portable Linux tests candidate; native macOS compatibility exception | Preserve native macOS validation where host-specific behavior is under test; use AIE/BDFS for supported Linux lanes. |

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

## GitLab CI first-pass inventory

The FSA `.gitlab-ci.yml` was inspected on 2026-12-24. It declares generic Alpine/Python job images and no explicit Incus runner tags or BDFS namespace integration in the checked-in pipeline. The default runner executor therefore must not be described as Incus+BDFS-backed.

| GitLab job family | Observed behavior | Initial classification | Required disposition |
|---|---|---|---|
| `readme-subsystem` | Validates README subsystem data, lock consistency, unit tests and policy quality. | CI validation workload candidate | Evaluate the Python validation/test payload on the shared AIE target + BDFS workspace; keep GitLab pipeline/event control in GitLab. |
| `support-bundle` | Manually creates and inspects a sanitized support bundle; remote inclusion is opt-in. | Read-only diagnostic workload / explicit exception | Keep remote collection disabled by default; use a disposable BDFS workspace if the bundle needs repository checkout or artifact processing. |
| `sync-forks`, `sync-from-gitlab`, `sync-upstream-mirrors`, `sync-kde-*`, `sync-pieroproietti-*`, `mirror-artifacts`, `mirror-to-ospf1896` | Forge synchronization and artifact/repository mirror operations. | CI orchestration / repository-write control plane | Do not treat these as Incus build workloads. Keep provider writes, credentials and mirror propagation under their existing authorization gates. |
| `critical-deploy-gitlab`, `provision:maintenance`, `maintain:storage` | Protected project/schedule/storage maintenance and optional pipeline triggering. | High-impact control plane | Keep outside general workload guests; require existing explicit authorization and separate operational gates. |
| `notify-poller`, `resolve-failures`, `rate-limit-rerun` | Poll GitHub notifications, AI-assisted failure resolution and workflow rerun dispatch. | Control-plane / AI remediation | Do not run with ambient provider credentials in a general build guest. Isolate any model/agent code as a separate workload, with #1011 authorization and narrowly scoped action adapters. |
| `token-health`, `secret-scan` | Credential-health observation and secret scanning. | Security control plane | Keep secret values outside BDFS workspaces and workload guests; scan only controlled source/artifact inputs. |
| Remaining scheduled sync/maintenance jobs | Git operations, metadata updates, branch cleanup and org maintenance. | Control-plane / repository-maintenance | Classify each script's write scope separately; do not migrate the control-plane orchestration merely to satisfy runner uniformity. |

The GitLab CI configuration needs a separate runner/executor mapping pass against the GitLab Enhanced Incus custom executor documented in BDFS. No claim is made that the current FSA GitLab pipeline is already using that executor or a BDFS blended namespace.


## Runner lifecycle, quota, and flush-control audit (2026-12-25)

A targeted source-level pass inspected the following additional workflows and their invoked scripts. These are runner-related control-plane components, not build/test payloads to relocate wholesale into Incus+BDFS:

| Workflow | Source-level observation | Classification / required boundary |
|---|---|---|
| `agent-budget-governor.yml` | Runs budget policy and billing/accounting scripts; reads provider usage and writes Actions variables/state, with provider control tokens. | Governance/control plane. Keep billing and policy credentials outside workload namespaces. Any actual agent task is a separate Incus+BDFS workload with its own profile and authorization. |
| `quota-monitor.yml` | Polls GitHub API quota and has an optional target-workflow dispatch path; uses `actions: write` and `SYNC_TOKEN`. | Quota observation plus conditional workflow dispatch. Keep dispatch in the control plane, preserve dry-run/monitor-only behavior, and gate every target through existing authorization and workflow bindings. |
| `quota-reserve.yml` | Computes and records quota reservation state; uses `actions: write` and the shared sync credential. | Capacity/quota control plane. Do not create a second runner scheduler; feed #1015 capacity policy and retain auditable reservation state. |
| `runner-status.yml` | Observes queued/running jobs and forge capacity, then creates or updates the `FORGE_CAPACITY_GITHUB` Actions variable before producing a status report. | Read/observe plus bounded control-plane state write, not strictly read-only. Keep the write under its existing authority and ensure the snapshot is treated as evidence, not as a lease or execution grant. |
| `queue-manager.yml` | Deduplicates queued workflow runs and can cancel queued runs; uses `actions: write`. | Queue/lifecycle mutation. Keep under #1015 and #1011; do not move it into a guest workload or treat queue cancellation as build execution. |
| `flush-lifecycle.yml` | Holds a protected pipeline lease, polls quota, dispatches child workflows, and coordinates lifecycle cleanup using `SYNC_TOKEN`. | High-impact orchestration/control plane. Preserve explicit plan/rehearsal/live modes, lease ownership, fail-closed guards, and independent authorization. No Incus migration of the dispatcher itself. |
| `full-chain-flush.yml` | Orchestrates repository sync, import, shell-tool, README and other child workflows; live mode can mutate repository/mirror state and uses forge/activity credentials. | High-impact control plane. The downstream build/test payloads may be separately eligible; dispatch, sync, publication, notification and mirror writes remain separately authorized. |
| `flush-active-watchdog.yml` | Releases a protected lifecycle lease only when workflow/run identity matches the recorded owner. | Lifecycle recovery/control plane. Keep identity-bound compare-and-clear and evidence; do not place this in the workload guest. |
| `list-active-runs.yml` | Lists queued and running workflow executions for operator visibility. | Read-only control-plane observation; keep lightweight and outside Incus. |
| `resolve-ci.yml` | Discovers CI targets, then can rerun/dispatch remediation and validate/restore workflow files; has contents/issues/actions write permissions and GitHub/GitLab token access. | Mixed control plane and repository mutation. Separate discovery from remediation; actual remediation build/test payloads may use Incus+BDFS, but forge writes and reruns remain independently authorized. |

### Control-plane safety findings

- A `bdfs-native` or `self-hosted` runner label is not proof of an Incus instance, a BDFS namespace, or a verified workspace. Runtime identity and manifest evidence are required.
- Runner capacity observation and quota accounting must not be confused with allocation, lease ownership, or execution authorization. #1015 remains the lifecycle/capacity authority and #1011 remains the authorization authority.
- `runner-status.yml` writes the `FORGE_CAPACITY_GITHUB` Actions variable. Its classification is therefore observation plus a bounded state write, not purely read-only.
- `queue-manager.yml`, `quota-monitor.yml`, `flush-lifecycle.yml`, `full-chain-flush.yml`, and `resolve-ci.yml` can mutate queue, dispatch, repository, or workflow state. These are not workload candidates merely because they consume runner capacity.
- Secrets such as `SYNC_TOKEN`, GitLab tokens, billing/control tokens, and ActivitySmith credentials must not be mounted into general BDFS workspaces or exposed to untrusted build/agent payloads.
- This pass inspects the named workflow sources and selected called scripts. It does not certify all downstream child workflows, reusable workflows, every script branch, or the remaining workflow files.



## Privileged maintenance and security workflow audit (2026-12-25)

A further source-level pass inspected privileged deployment, maintenance, token, support, and PR lifecycle workflows. These remain control-plane/security operations; they are not Incus+BDFS workload stages:

| Workflow | Observed behavior | Classification / required boundary |
|---|---|---|
| `critical-deploy.yml`, `critical-deploy-all.yml` | Protected, serialized deployment orchestration; uses the sync token, write-capable GitHub permissions, lifecycle sentinel/lease logic, and multiple provider deployment scripts. | High-impact control plane. Never migrate or activate as a generic guest workload. Keep protected authorization, lease ownership, quota gates, and provider-specific mutation boundaries. |
| `provision-maintenance.yml` | Provisions GitLab maintenance schedules using a GitLab maintenance token. | Provider administration/control plane. Separate from build/test workloads; no schedule provisioning under this integration. |
| `org-storage-maintenance.yml` | Performs GitHub/GitLab organization storage maintenance with provider tokens. | Provider administration/control plane. Keep secrets outside BDFS workspaces and require separately authorized provider writes. |
| `rotate-token.yml` | Rotates provider credentials and updates tracked expiry metadata; follow-up cleanup has Actions write access. | Credential lifecycle/security control plane. Explicitly out of scope; no token reads, rotations, or cleanup actions performed. |
| `token-health.yml` | Checks token availability/health and can create issue notifications using provider credential references. | Security observation/notification control plane. Do not expose token values or inject them into build/agent environments. |
| `support-bundle.yml` | Collects and inspects diagnostic bundles, with an optional upload/send path using dedicated upload credentials. | Diagnostic control plane with separately gated data egress. Keep bundle creation/inspection distinct from upload; never place support-upload credentials in workload namespaces. |
| `gl-storage-scan.yml` | Runs a GitLab storage scan using a GitLab sync token. | Read-oriented provider diagnostic/control plane; keep outside Incus workload execution unless a future scan payload has an explicit isolated profile and no provider secret exposure. |
| `pr-lifecycle-guard.yml` | Reuses queue-manager logic to manage PR lifecycle/queued runs and carries Actions write permission. | Forge lifecycle control plane; use #1015/#1011 and preserve protected-workflow exclusions. |
| `pin-workflows.yml` | Ratchets/pins workflow action references and can write repository content and pull-request changes. | Repository-maintenance control plane. Do not run as a guest build; keep repository writes independently authorized and reviewed. |

### Explicit non-actions

This audit did not run critical deployment, GitLab schedule provisioning, organization storage maintenance, token rotation, support-bundle upload, workflow pinning, or any provider mutation. Workflow definitions and their permission/script boundaries were inspected only. The integration branch does not grant permission to execute these operations.



## Runner-adjacent workflow audit — additional source tranche (2026-12-26)

This tranche inspected additional workflow definitions and selected called scripts on the default branch. The classifications below are source-level findings, not runtime qualification or migration evidence.

| Workflow / component | Observed behavior | Classification / required boundary |
|---|---|---|
| `.github/workflows/build-selfhosted.yml` | Production XanMod kernel build path; runs on `self-hosted` plus architecture labels, installs dependencies on the runner, builds/packages kernels, uploads artifacts, and can publish GitHub Releases for tag/manual runs. | Build/package payload is an Incus+BDFS candidate only after architecture, resource, toolchain, and device needs are represented by a verified AIE target and BDFS workspace. Native self-hosted execution is not proof of Incus isolation. Release publication remains a separate, explicitly authorized operation. |
| `.github/workflows/bdfs-package.yml` | Grants `contents: write`; real export runs on `bdfs-native`, calls `fsa-api/core/adapters/bdfs/export.sh`, uploads artifacts, and has an optional release-upload path using `SYNC_TOKEN` or `github.token`. | BDFS export/package workload candidate, but `bdfs-native` is only a label and does not prove Incus placement or a mounted/verified BDFS namespace. Separate export planning/materialization from artifact publication; keep release credentials and release writes out of the workspace. Review whether workflow-wide contents write can be reduced for dry-run/build-only paths. |
| `.github/workflows/opencode.yml` | Accepts `issue_comment` and `pull_request_review_comment` events; comment text containing `/oc` or `/opencode` admits the job. Runs on hosted Ubuntu, grants `id-token: write`, and injects `ZHIPU_API_KEY` into the coding-agent action. Checkout disables persisted Git credentials. | High-risk AI workload admission/control boundary. Comment text and checked-out repository content are untrusted. Do not classify as Incus+BDFS-ready until authenticated event/author/PR-state admission, prompt-injection boundaries, narrowly scoped credentials, OIDC audience/subject restrictions, disposable Incus isolation, and BDFS workspace evidence are implemented and tested. The existing workflow is not proof of such isolation. |
| `.github/workflows/auto-merge-prs.yml` and `scripts/auto-merge-prs.sh` | The workflow currently declares a disabled job with `if: ${{ false }}`, read-only contents/PR permissions, and an explicit comment that the legacy executor is unreachable from this workflow. The retained shell script itself still contains native auto-merge and direct-merge paths, including optional branch deletion and behind-branch update behavior. | Current workflow entry point is disabled; do not infer that automatic merging is active. The legacy script remains a latent high-impact merge executor if another caller invokes it. Keep it unreachable absent a separate governance decision and authorization; audit all references/callers before any re-enablement. |
| `.github/workflows/generate-notebooklm.yml` | Supports backend registration that writes configuration/docs, pushes a branch and opens a PR; generation can consume NotebookLM/backend credentials and optionally upload generated output to a release. | Mixed external-service workload and repository/release control plane. Content generation may be separately evaluated as an isolated workload; backend registration, secret handling, PR creation and release upload remain distinct control-plane operations. Do not pass backend credentials into a general BDFS workspace. |
| `.github/workflows/repo-manifest.yml` | Grants `contents: write`, passes `SYNC_TOKEN` to export/import logic, can import repositories/register ongoing sync, and commits/pushes manifest or registration changes to `main`. | Repository/org administration and synchronization control plane, not a generic build workload. Keep provider credentials and repository creation/import/write operations outside workload namespaces and subject to explicit authorization. |
| `.github/workflows/sync-in.yml` | Describes a self-hosted server role with Docker access to the Sync-in host or SSH access; performs service deployment/health coordination. | Host/service administration control plane. Do not place host Docker/SSH authority in a general Incus+BDFS build workspace. |
| `.github/workflows/mirror-flatpak.yml`, `.github/workflows/mirror-rpm.yml` | Mirror package workflows download/build or assemble repository content and publish to hosted repository destinations; the scripts support rate-limit rerun controls. | Mixed package-processing workload and publication/mirror control plane. Any reproducible package build can be separately profiled for Incus+BDFS; publication, repository mutation and mirror propagation remain separately authorized. |
| `.github/workflows/repo-manifest.yml`, `.github/workflows/sync-in.yml`, `.github/workflows/mirror-flatpak.yml`, `.github/workflows/mirror-rpm.yml` | Workflow permissions, credentials and scripts cross repository, organization, external service, host or publication boundaries. | Preserve the distinction between an isolated build artifact and the privileged action that consumes or publishes it. |

### Documentation and governance consistency

- At the start of this audit, default-branch `AGENTS.md` described `scripts/auto-merge-prs.sh` as an active automatic-merge mechanism, while `auto-merge-prs.yml` had an unconditional-false job and read-only permissions. This PR corrects the `AGENTS.md` section on its feature branch to state that automatic merging is disabled and the legacy executor must not be invoked absent separate authorization. The legacy script remains merge-capable; indexed code search found no additional workflow caller, but a complete indirect/dynamic caller audit remains open.
- A successful PR-event validation run establishes that the current validation jobs passed; it does not establish runtime Incus isolation, BDFS namespace materialization, least-privilege for all workflows, or authorization to execute release/provider operations.
- No auto-merge, build, package export, external-service generation, host deployment, repository import, mirror publication, workflow dispatch, credential use/rotation, or provider mutation was performed as part of this source audit.


## BDFS development workflow privilege correction (2026-12-26)

A direct source trace of the four `bdfs-dev*` workflows, `scripts/bdfs-dev.sh`, and `tests/test_bdfs_safety.py` changes their initial classification:

- The workflows expose create/drop/list/commit/status actions and call `scripts/bdfs-dev.sh`. For non-dry-run requests they invoke the script through `sudo -n`, passing host state and allowed-root settings.
- `scripts/bdfs-dev.sh` requires root for workspace creation and drop; it delegates to BTRFS, overlayfs and DwarFS backend scripts, tracks host mountpoints, can enter a workspace through `chroot`, and can commit workspace contents into an OSTree branch. This is privileged host workspace/storage lifecycle management, not just a sandboxed build/test job.
- `BDFS_ALLOWED_ROOTS` constrains accepted paths and workspace names are validated, but those checks do not establish Incus guest isolation or replace a provider-side disposable-project/lease policy.
- The safety tests cover dry-run non-mutation, workspace-name traversal rejection, backend script invocation constraints, mocked DwarFS export and basic workflow label/environment/script assertions. They do **not** assert an Incus instance identity, IES/AIE target descriptor, BDFS namespace manifest digest, guest boundary, or cleanup evidence.
- Therefore the existing `bdfs-dev*` workflows must not be counted as completed Incus+BDFS runner migration. Keep them classified as privileged host administration until an explicit typed service boundary moves the actual storage operations behind qualified IES/AIE + BDFS contracts and verified cleanup/authorization controls.

This correction supersedes the earlier provisional “Incus + BDFS workload candidate” classification for these four workspace-management workflows. It does not imply that their underlying filesystem operations can never be offered inside an Incus guest; it means the current host-side implementation is not that guest implementation.


## Forge automation, release, and dispatch workflow audit (2026-12-26)

The current default-branch directory contains 200 workflow files. This source tranche inspected the following additional workflow definitions. These are primarily orchestration, repository mutation, release, or provider-control operations; they should not be migrated wholesale into Incus+BDFS guests.

| Workflow | Source-level observation | Classification / required boundary |
|---|---|---|
| `.github/workflows/merge-ready-prs.yml` | Manual entry point currently contains an unconditional-false job with read-only contents/PR permissions. | Disabled merge-adjacent control plane. Do not infer merge readiness or merge execution from the workflow name. Keep disabled unless separately authorized and independently validated. |
| `.github/workflows/agnostic-ready-for-review.yml` | Runs offline contract tests on hosted Ubuntu for the Agnostic Ready For Review engine. | Offline validation workload; the workflow itself does not prove any live PR state mutation or Incus+BDFS runtime. Keep any future PR-ready mutation behind its own explicit, least-privilege action boundary. |
| `.github/workflows/agnostic-safe-rebase.yml` | Runs planner tests for safe-rebase behavior on hosted Ubuntu. | Offline planner/validation workload candidate. Actual branch update/rebase operations remain forge mutations and must not be conflated with the planner tests. |
| `.github/workflows/fsa-api.yml` | Manual FSA API workflow runs on hosted Ubuntu and injects `GH_TOKEN` and `FSA_AUTH` into API operations. | Forge/API control plane. Keep authorization and provider credentials outside general BDFS workspaces; isolate any separately identified untrusted compute payload. |
| `.github/workflows/fsa-api-containment.yml` | PR/push containment checks on hosted Ubuntu, including shell validation. | Offline security/validation workload candidate; no Incus runtime evidence is supplied by this workflow. |
| `.github/workflows/ota-release.yml` | Grants contents and pull-request write permissions, calls reusable lifecycle/SBOM workflows, and its delivery path uses `SYNC_TOKEN` and can commit/push changelog changes to `main`. | Release orchestration and repository mutation control plane. SBOM/build payloads can be separately profiled; release publication, main-branch writes and token use remain separately authorized. |
| `.github/workflows/ota-self-update.yml` | Scheduled/manual OTA self-update grants contents/PR write permissions, uses sync credentials, creates commits/branches and pushes updates. | Repository maintenance/update control plane. Keep write-capable credentials and git push operations outside workload guests. |
| `.github/workflows/mirror-chain-dispatch.yml` | Multi-stage mirror chain coordinates GitHub/GitLab mirror jobs and source operations using sync tokens and destination credentials. | Provider dispatch and mirror-write control plane. Keep all provider tokens and mirror propagation outside BDFS build workspaces; any artifact build is a separate workload. |
| `.github/workflows/pre-mirror-ci-gate.yml` | Can be invoked by `workflow_run`, manual dispatch or workflow call; uses Actions write permission and `SYNC_TOKEN` for gate/dispatch behavior. | CI admission and downstream dispatch control plane. Do not move the dispatcher into a guest; preserve event provenance and authorization. |
| `.github/workflows/workflow-completion-router.yml` | Scheduled/manual completion router with `actions: write`; polls workflow runs and performs targeted workflow dispatch calls using `SYNC_TOKEN`. | Workflow orchestration/control plane. Keep dispatch, queue decisions and credentials outside workload namespaces. |
| `.github/workflows/onboard-repo.yml` | Handles repository onboarding, quota checks and optional downstream workflow dispatch using `SYNC_TOKEN`. | Repository onboarding/provider mutation control plane. Downstream build/test jobs may be separately eligible; onboarding and dispatch are not. |
| `.github/workflows/import-repo.yml` | Manual import workflow with contents write permission and GitHub/GitLab/Bitbucket/Gitea credentials. | Multi-forge repository import/control plane. Never expose provider tokens to a general BDFS workspace. |
| `.github/workflows/update-infra-deps.yml` | Scheduled/manual dependency scan/update uses `SYNC_TOKEN` to create branches and PRs. | Repository maintenance control plane. Dependency analysis/test payloads may be separately profiled; branch and PR writes remain separate. |
| `.github/workflows/release.yaml` | Builds a versioned Incus Windows Toolkit archive and publishes release assets with contents write permission. | Archive/build payload is a potential Incus+BDFS workload; release creation/upload remains a separate release operation. |
| `.github/workflows/push-kernel-content.yml` | Uses `SYNC_TOKEN` and git push to publish kernel content to a target repository. | Repository publication control plane, not a generic build/test job. Keep destination credentials and push operations separate from artifact generation. |

### Related source-search findings

- Code search found the retained `scripts/auto-merge-prs.sh` referenced by its own source, generated source-tree documentation, `AGENTS.md`, and containment tests; no additional workflow caller was found in the indexed default-branch results. This is not a proof that no indirect/dynamic caller exists, so retain the caller-audit requirement.
- Both `auto-merge-prs.yml` and `merge-ready-prs.yml` currently have disabled jobs and read-only permissions. The legacy merge script must remain dormant and must not be treated as an enabled runner workload.
- The current `bdfs-dev*` workflow safety tests assert runner label/environment and script invocation plus local safety cases; they do not assert Incus guest identity or BDFS manifest evidence.

No dispatch, repository import, branch/PR mutation, release publication, mirror operation, merge, or provider write was performed during this audit.


## Pinned GitLab Incus executor and BDFS integration qualification (2026-12-26)

The BDFS `integrations/gitlab-enhanced` submodule points to GitLab project `openos-project/git-management_deving/gitlab-enhanced` at immutable gitlink commit `b61a6a0af21554fd138401e2ab21538248eaf0da`. The corresponding GitLab project default branch has since advanced to `aecae5eabbaeaa655b6e158a831ebef77c9111d6`; source review for BDFS consumption was performed against the pinned gitlink commit, not silently substituted with the newer branch head.

### What is actually implemented at the pinned revision

- `runtime/incus/runner/` contains a real GitLab custom executor: `config.sh`, `prepare.sh`, `run.sh`, `cleanup.sh`, installer and `config.toml`.
- `prepare.sh` launches a fresh ephemeral Incus container named `ci-job-<CI_JOB_ID>`, using `INCUS_RUNNER_PROFILE` (default `gitlab-runner`) and an image alias (`gitlab-enhanced/ci-base:latest`, or fallback `ubuntu:24.04`). It waits for the container, then creates `/builds` and `/cache`.
- `run.sh` pushes each GitLab job step script into the container and executes it with `incus exec`; `cleanup.sh` deletes the job container.
- The default `gitlab-runner` Incus profile is unprivileged (`security.privileged: false`) and uses bounded CPU/memory settings. This is a genuine Incus execution backend, but it does not by itself provide a BDFS blended namespace or manifest/materialization evidence.
- The executor uses mutable image aliases and, on fallback, downloads the GitLab runner helper from a `latest` URL. A production qualification should bind the image to an immutable fingerprint/digest and pin helper provenance/version, then include both in job evidence.
- The custom executor's `prepare.sh` reads `INCUS_RUNNER_PROFILE`; it does not contain a tag-to-profile mapping. The BDFS setup guide's description of selecting `bdfs-privileged` through `INCUS_PROFILE`/a `privileged` tag therefore needs reconciliation against the actual runner environment and configuration. A host-wide profile override would make every job on that runner use the selected profile, so privileged integration tests should use a separate constrained runner pool/service identity rather than silently elevating general jobs.
- The BDFS `ci/incus-profile-bdfs.yaml` explicitly enables `security.privileged: true` and nesting, passes host `/dev` through, exposes FUSE, and selects a bridged network. This is a specialized high-privilege integration-test profile, not the general build profile and not evidence of a BDFS namespace.

### Separate GARM provider path

The pinned GitLab Enhanced repository also contains `runtime/garm-provider-gitlab`, whose README labels the provider **scaffold / work in progress**. Its config can select `bdfs-privileged` and register ephemeral runners with `privileged,self-hosted,incus` tags using a GitLab `create_runner` token. This is a distinct provider path from the custom executor; its presence in source does not establish a live, qualified GARM/GitLab provider or authorized credentials/host. Treat it as design/scaffold evidence only until the provider is built, conformance-tested and qualified on an explicitly authorized disposable host/project.

### FSA adoption state

The FSA `.gitlab-ci.yml` currently declares generic Alpine/Python job images and does not add the Incus runner tags needed to route its jobs to this custom executor. Thus:
1. GitLab Enhanced has a real Incus custom executor implementation at the BDFS-pinned submodule revision.
2. The BDFS privileged integration profile exists, but its selection mechanism/documentation needs reconciliation and it must remain isolated from general jobs.
3. The executor does not currently prove BDFS blended namespace materialization or manifest digest binding.
4. FSA GitLab jobs are not shown as routed to this executor.
5. The GARM GitLab provider is explicitly WIP and is not a production/live qualification.

No runner was registered, no Incus host/socket was accessed, no job was dispatched, no privileged profile was activated, and no BDFS namespace or host resource was created.


## Observed FSA GitLab runner execution evidence (2026-12-26)

A read-only check of the GitLab mirror project `openos-project/ops/fork-sync-all` (project ID `83526937`) found:

- Its latest `main` pipeline is pipeline IID 78 / ID `3146245015`, commit `fde9ab930b1bb92d6b8617f72782b52f3a3afc34`, created 2026-12-03, status `manual`.
- The pipeline's `readme-subsystem`, `support-bundle`, `provision:maintenance`, and `init-kde-groups-mirror` jobs were manual/not started. The only completed job shown was `secret-scan`, which succeeded on shared GitLab instance runner ID `54907241` (`k8s.saas-linux-small-amd64.runners-manager.gitlab.com/default`), with no Incus tag.
- The FSA GitLab project currently has no demonstrated pipeline execution routed through the BDFS-pinned GitLab Enhanced Incus custom executor. This corroborates the source-level finding that the checked-in FSA `.gitlab-ci.yml` uses generic images and does not declare the `incus,self-hosted` job tags.
- This is evidence about the latest observed pipeline, not a claim that no runner is registered elsewhere or that all future pipelines must use the same executor. No pipeline was created, retried, played, cancelled, or modified.



## Repository, registry, notification, and security workflow tranche (2026-12-26)

| Workflow | Source-level behavior | Classification / required boundary |
|---|---|---|
| `.github/workflows/audit-arch-repos.yml` | Scheduled/manual architecture repository audit; read-only contents permission and sync-token API access for inventory. | Read-only control-plane inventory/reporting. It may remain hosted; do not mount sync credentials in a BDFS workspace. |
| `.github/workflows/bootstrap-org.yml` | Manual organization bootstrap accepts source and destination GitHub/GitLab credentials, writes target organization bootstrap secrets/configuration, and can dispatch post-bootstrap workflows. | High-impact organization administration/provider control plane. Keep source/destination credentials, org administration and dispatch outside workload namespaces; require explicit target allowlists and authorization. |
| `.github/workflows/clone-org.yml` | Manual organization clone with contents write; uses GitHub/GitLab/Bitbucket/Gitea credentials and commits/pushes registered-import state. | Multi-forge repository creation/import and registry mutation control plane. |
| `.github/workflows/cleanup-pollution.yml` | Manual or workflow-run triggered report; reads GitHub/GitLab state and emits a cleanup-pollution report. | Read-only control-plane reporting; keep tokens read-only and do not infer that the report performs cleanup. |
| `.github/workflows/dependency-risk-audit.yml` | Reads dependency/security-alert information and writes labels/issues for vulnerability backlog tracking. | Mixed security-analysis workload and issue-publication control plane. Isolate source/dependency scanning in Incus+BDFS if needed; keep issue/label writes and tokens in a separate least-privilege publisher. |
| `.github/workflows/gen-arch-config.yml` | Manual architecture configuration generation installs cross-compilers/toolchains (including AArch64 and RISC-V) and executes build/configuration steps. | Build/config-generation workload candidate for architecture-specific Incus+BDFS profiles, subject to toolchain/image pinning and resource bounds. |
| `.github/workflows/generate-sbom.yml` | Generates SBOM/security metadata using pinned scanner/tool versions and workflow artifacts; supports push, schedule, manual and reusable-workflow invocation. | SBOM generation is an isolated workload candidate. Keep any registry/release upload or issue publication separate; record scanner/image and input digests. |
| `.github/workflows/git-platform-sync.yml` | Scheduled/workflow-run/manual bidirectional platform sync uses GitHub and GitLab tokens and retries provider pushes. | Forge sync/mirror control plane. Provider credentials and remote writes must remain outside build workspaces. |
| `.github/workflows/manage-subtrees.yml` | Scheduled/manual subtree sync/commands grant contents write and commit/push subtree changes using `SYNC_TOKEN`. | Repository structure maintenance control plane; any subtree merge conflict analysis can be isolated, but final branch writes remain separate. |
| `.github/workflows/mirror-orgs-full.yml` | Full organization mirroring can create missing destination repositories and `git push --mirror` across repositories. | High-impact mirror/provider write control plane; never treat as generic build work or propagate without explicit mirror authorization. |
| `.github/workflows/mirror-orgs-watchdog.yml` | Manual watchdog uses Actions write permission and sync credentials to retry/dispatch failed mirror workflows. | Retry/dispatch control plane. |
| `.github/workflows/notify-poller.yml` | Scheduled/manual poller reads workflow state, checks sync-token expiry and can dispatch failure-resolution/token-health workflows. | Polling, notification and workflow-dispatch control plane; token-expiry metadata may be observed read-only, but no credential material enters a workload namespace. |
| `.github/workflows/notify-manager.yml` | Workflow-run/manual notification manager reads workflow and repository state and can perform auto-triage actions through GitHub API. | Control-plane triage/issue management. Keep any agent reasoning separate from the privileged GitHub writer. |
| `.github/workflows/ota-reconcile.yml` | Scheduled/manual OTA reconciliation reads/writes OTA state using sync credentials. | OTA metadata/repository control plane; any image/package verification is a distinct workload. |
| `.github/workflows/readme-wizard.yml` | Manual wizard has contents and pull-request write permissions and can update README content/create or update PRs. | Repository content/PR mutation control plane. Treat generated text as untrusted until validated; no broad token in a BDFS workspace. |
| `.github/workflows/seed-patchset-branches.yml` | Manual branch seeding grants contents write and uses sync credentials to create/update patchset branches. | Repository branch mutation control plane. |
| `.github/workflows/setup-gitlab-schedules.yml` | Manual workflow uses GitLab API token to create/update scheduled pipeline definitions. | GitLab schedule administration control plane. |
| `.github/workflows/sync-registry-backend.yml` | Manual registry backend synchronization grants contents write and uses sync credentials to update registry repository data. | Engine/registry mutation control plane; #1168 remains the canonical registry authority. |
| `.github/workflows/sync-registry-sources.yml` | Scheduled/workflow-run/manual registry source sync grants contents write and uses GitHub merge-upstream API, with force-reset fallback on divergence. | Registry/source synchronization control plane with potentially destructive ref updates; preserve explicit branch/ref allowlists and #1168 authority. |
| `.github/workflows/upstream-contribute-caller.yml` | Current workflow is an explicit unavailable/stub job rather than an active contribution runner. | Inactive/unavailable integration; do not infer upstream contribution capability or dispatch. |

### Security and workload separation

- The security and dependency analysis payloads (`dependency-risk-audit`, `generate-sbom`, and architecture configuration generation) are candidates for isolated Incus+BDFS execution only after immutable source/image pins and output digests are recorded.
- Organization bootstrap, repository cloning/import, platform sync, subtree writes, mirror creation, registry mutation, branch seeding, GitLab schedule administration, issue triage and workflow dispatch remain control-plane actions.
- No organization bootstrap, repository creation/import, branch update, mirror push, registry sync, GitLab schedule change, issue write, or workflow dispatch was executed during this source audit.


## Publication, repository cleanup, and flush-preparation tranche (2026-12-26)

| Workflow | Source-level behavior | Classification / required boundary |
|---|---|---|
| `.github/workflows/delete-stale-repos.yml` | Manual cross-forge cleanup can delete GitHub repositories with `delete_repo` scope and delete GitLab projects with owner-level API credentials; includes dry-run output. | Destructive provider/repository administration. Treat dry-run as planning only; real deletion requires a separately scoped explicit authorization and strict owner/repository allowlist. Never execute inside a workload guest. |
| `.github/workflows/deploy-book.yml` | Builds mdBook documentation, then deploys through GitHub Pages with Pages write and OIDC permissions. | Documentation build is a workload candidate; Pages deployment/OIDC publication is a separate privileged release/deploy operation. |
| `.github/workflows/merge-to-monorepo.yml` | Manual operation with contents write and sync credentials; uses git-filter-repo and git operations to assemble/merge source repositories into a monorepo. | Repository assembly and branch mutation control plane. Source analysis/filtering may be isolated, but final history/ref writes and repo creation require separate authorization. |
| `.github/workflows/mirror-artifacts.yml` | Mirrors GitHub releases, GHCR images, Flatpak bundles and RPM packages; grants packages write and pushes Flatpak/RPM repository content. | Mixed artifact processing and multi-registry publication. Build/verification can be Incus+BDFS workloads; package registry/release/gh-pages writes remain a separately authorized publisher. |
| `.github/workflows/mirror-ghcr.yml` | Mirrors OCI images to GHCR with packages write and sync credentials. | Registry publication control plane; image build/scan may be separate workloads, but destination push credentials must not be mounted into general namespaces. |
| `.github/workflows/mirror-pypi.yml` | Publishes/mirrors Python packages using OIDC trusted publishing and sync credentials. | Package publication control plane. Build/test can be isolated; trusted-publishing identity and upload are separate. |
| `.github/workflows/mirror-releases.yml` | Scheduled/manual release mirroring to OSP/OOC organizations using sync credentials. | Release/mirror publication control plane. |
| `.github/workflows/onboard-bugzilla.yml` | Manual Bugzilla onboarding grants contents/PR write, consumes Bugzilla API key and sync token, and can commit/push onboarding configuration to main. | External service/repository administration control plane. Keep Bugzilla credentials and main-branch writes outside workload namespaces. |
| `.github/workflows/ota-discover.yml` | Scheduled/manual OTA discovery grants contents/PR write and uses sync credentials to discover/update OTA registration state. | OTA repository/PR control plane. |
| `.github/workflows/ota-opt-in.yml` | Manual opt-in commits/pushes OTA configuration to a repository and opens a registration PR; uses sync credentials. | Explicit opt-in and repository mutation control plane; a generated PR is not itself approval to activate upstream delivery. |
| `.github/workflows/pin-manager.yml` | Scheduled/manual action pin management grants contents/PR write and uses multiple tokens to update pinned action references and PRs. | Supply-chain maintenance control plane. Any static analysis of candidate refs may be isolated; publishing pin changes remains separate. |
| `.github/workflows/post-flush-prep.yml` | Read-only post-flush verification checks GitHub/GitLab state and collects evidence. | Read-only control-plane verification; it does not represent a workload requiring Incus. |
| `.github/workflows/pre-flush-prep.yml` | Orchestrates quota/capacity checks, actions/PR permissions, GitHub/GitLab tokens, and downstream workflow dispatch/wait operations. | Flush lifecycle orchestration/control plane. Keep dispatch, quota reservation, queue state and provider credentials outside BDFS workloads. |
| `.github/workflows/reconcile-org-refs.yml` | Scheduled/manual reconciliation of GitHub and GitLab organization refs using provider tokens. | Cross-forge organization metadata/control plane. |
| `.github/workflows/shallow-reclone-chromium.yml` | Manual Chromium mirror reclone uses GitLab API/write credentials and performs source repository maintenance. | Provider/repository maintenance control plane, not a generic build job. |
| `.github/workflows/sync-registered-imports.yml` | Scheduled/manual registered-import synchronization pushes GitHub/GitLab/Bitbucket/Gitea repositories using multi-provider credentials and contents write. | Multi-forge mirror/import write control plane. |
| `.github/workflows/sync-to-gitlab.yml` | Explicit deprecated no-op stub that directs users to `git-platform-sync.yml`. | Inactive/deprecated; do not treat as a separate runner workload or active sync implementation. |
| `.github/workflows/sync-uaa-vendor.yml` | Scheduled/manual vendor synchronization grants contents write, uses sync credentials and commits vendor updates. | Vendor repository mutation control plane. Any vendored-source build/test can be separately isolated. |
| `.github/workflows/sync-upstream-sources.yml` | Scheduled/manual upstream source sync and one-shot patch-origin operation use sync credentials and Git operations. | Source synchronization/provenance control plane. Keep upstream writes/ref mutation separate from workload execution. |
| `.github/workflows/upload-notebooklm.yml` | Manual workflow uploads generated NotebookLM assets to a GitHub Release with contents write and sync credentials. | Release asset publication control plane; generation and upload must remain separate. |

### Separation rules reaffirmed

- A successful build, SBOM, archive, documentation site, or package artifact does not authorize release creation, registry push, Pages deployment, mirror propagation, repository deletion, or main-branch mutation.
- Pre/post flush preparation and quota/dispatch logic remain orchestration/control-plane tasks; only an explicitly identified build/test payload should be placed in an Incus+BDFS execution profile.
- No repository was deleted, monorepo assembled, package/release/Pages asset published, Bugzilla integration activated, OTA opt-in written, action pin updated, Chromium mirror recloned, or flush lifecycle dispatched during this audit.


## Accessibility, documentation, and repository-governance workflow tranche (2026-12-26)

| Workflow | Source-level behavior | Classification / required boundary |
|---|---|---|
| `.github/workflows/codeql-analysis.yml` | Scheduled/push/PR CodeQL analysis on hosted Ubuntu. | Security-analysis workload candidate for Incus+BDFS only if CodeQL runtime, SARIF upload and permissions are supported; code scanning result publication remains a separate GitHub security control-plane action. |
| `.github/workflows/a11y-pr-gate.yml` | PR-triggered UI accessibility checks; writes PR comments and check results with pull-request/checks write permissions. | PR validation/control-plane gate. Lint/axe payload may be isolated; check-run and PR-comment publication remain least-privilege forge operations. |
| `.github/workflows/check-accessibility.yml` | Accessibility audit installs TTS/Braille/WCAG tools, generates JSON/audio/Braille outputs, uploads artifacts, and can commit/push outputs to repositories. | Accessibility scanning and artifact generation are Incus+BDFS workload candidates; cross-repository API access and audio/Braille commit/push remain separate writer operations. |
| `.github/workflows/create-ooc-subgroups.yml` | Manual GitLab subgroup creation and GitHub configuration/PR writes using GitLab and GitHub tokens. | Organization/group administration control plane. |
| `.github/workflows/create-readmes.yml` | Scheduled/manual README creation across repositories with contents write and sync credentials. | Repository content mutation control plane; generated README text should be treated as untrusted until validation. |
| `.github/workflows/generate-repo-descriptions.yml` | Scheduled/manual generation and update of repository descriptions using GitHub API credentials. | Repository metadata control plane; generation can be isolated, but metadata writes stay outside the workload namespace. |
| `.github/workflows/gitbook-oss.yml` | Clones/updates GitBook OSS from its moving default branch, installs Node/Bun (Bun uses `latest`), builds renderer, optionally exports static docs and uploads artifacts. | Renderer build/export is a workload candidate, but upstream source and toolchain are not fully immutable. Pin source commit, Node/Bun versions and build image before reproducible Incus+BDFS adoption; keep publication separate. |
| `.github/workflows/generate-dep-graph.yml` | Generates machine-readable/Markdown/DOT dependency graph artifacts and can commit/push them using sync credentials. | Graph generation is an isolated workload candidate; repository commit/push is a separate writer. |
| `.github/workflows/fsa-layout-reconciliation.yml` | Runs layout engine/reconciliation unit tests and produces a read-only plan with inventory digest and collision counts. | Offline validation/planning workload; no live repository mutation or Incus runtime is required. |
| `.github/workflows/full-audit.yml` | Scheduled/manual broad audit parses workflows, checks shell syntax, permissions, quota/tier registries, workflow sync, assets, vendor and dispatch wiring. | Read-only repository control-plane validation. Its audit script may be run in an isolated CI environment, but no separate Incus workload is needed for ordinary static checks. |
| `.github/workflows/eco-audit.yml` | Measures energy use, runs an audit script, and can publish a generated report PR. | Audit/measurement payload is a workload candidate; energy measurement may require host-specific telemetry. Keep PR publication separate and optional. |
| `.github/workflows/enforce-agnostic-vendor.yml` | PR/push static scan enforces agnostic vendor rules with contents read. | Offline policy-validation workload; no live provider or BDFS namespace writes. |
| `.github/workflows/reconcile-identity-assets.yml` | Reconciles identity assets and commits/pushes generated changes with sync credentials. | Repository content writer/control plane; image/asset transformation can be separately isolated. |
| `.github/workflows/sync-btrfs-devel-branches.yml` | Scheduled/manual Btrfs development branch synchronization using sync credentials. | Source/ref synchronization control plane, not build/test execution. |
| `.github/workflows/sync-to-bugzilla.yml` | PR/manual Bugzilla integration uses Bugzilla API credentials and only acts on eligible merged-PR state. | External issue-tracker publication control plane; keep API key outside workload namespaces. |
| `.github/workflows/sync-template.yml` | Handles template propagation, new repository creation, content injection and registered-consumer propagation/dispatch. | Repository creation/template mutation control plane. Template validation can be isolated; repo writes and dispatch remain separate. |
| `.github/workflows/translate-docs.yml` | Scheduled/workflow-run/manual documentation translation grants contents write and pushes translated content using sync credentials. | Translation generation is a workload candidate; commit/push of generated content is a separate repository writer. |
| `.github/workflows/translate-readmes.yml` | Scheduled/manual AI README translation/normalization grants contents write and uses sync credentials/Models access. | Translation payload may run in Incus+BDFS with bounded model access; repository-wide writes and token use must be isolated to a separate publisher. |
| `.github/workflows/update-kde-builder-vendor.yml` | Manual vendor update commits/pushes vendor changes to main. | Vendor source/repository mutation control plane; any build/test of the vendor snapshot can be separately profiled. |
| `.github/workflows/update-readmes.yml` | Push/schedule/workflow-run/manual README update uses GitHub Models and sync credentials, writes repository files. | AI/documentation generation is a candidate workload; repository write authority and model/provider credentials remain separate and least-privilege. |

### Additional boundaries

- A11y, CodeQL, dependency graph, FSA layout and full-audit checks are validation or analysis, not evidence of Incus+BDFS runtime adoption.
- Documentation/translation/README generation may use Incus+BDFS for untrusted processing, but the GitHub writer must receive only validated artifacts and retain narrowly scoped publication authority.
- Build workflows that clone moving upstream branches or install `latest` toolchains are not reproducible until their sources, images and tools are pinned by immutable identity.
- No GitBook export, Pages deploy, README generation, translation, accessibility commit, identity-asset update, subgroup creation, Bugzilla update, template propagation, vendor push or generated-PR publication was executed during this audit.


## Trust registry, upstream contribution, and retry workflow tranche (2026-12-26)

| Workflow | Source-level behavior | Classification / required boundary |
|---|---|---|
| `.github/workflows/vouch-manage.yml` | Issue-comment/manual vouch management can update trust registry data, create branches/commits and PRs using sync credentials; grants contents/PR/issues write. | Trust-policy and repository mutation control plane. Comment-triggered commands require authenticated author/maintainer admission and strict input validation; no untrusted comment content should reach a privileged writer unchecked. |
| `.github/workflows/vouch-onboard.yml` | Manual/issues/scheduled onboarding uses GitHub/GitLab credentials and writes vouch registry state to main. | Trust registry administration control plane. |
| `.github/workflows/vouch-sync-codeowners.yml` | Scheduled/manual sync writes generated CODEOWNERS-related content to a branch and pushes with sync credentials. | Code-owner/trust policy repository writer; generated ownership changes require review and should not be auto-merged. |
| `.github/workflows/verify-fork-integrity.yml` | Scheduled/workflow-run/manual integrity checks with contents read and API reads. | Read-only control-plane verification; no workload namespace is required. |
| `.github/workflows/verify-mirror-integrity.yml` | Manual/reusable mirror integrity checks read GitHub/GitLab state and compare mirror pairs. | Read-only control-plane verification. |
| `.github/workflows/trigger-readme-update.yml` | Manual batch dispatcher triggers README update workflows across OSP-bound repositories using sync credentials. | Workflow dispatch control plane; generated README processing belongs in downstream workload, not the dispatcher. |
| `.github/workflows/trigger-artifact-mirror.yml` | Release/manual trigger dispatches artifact mirroring in FSA using sync credentials. | Release event/dispatch control plane; no build or publication occurs in the dispatcher itself. |
| `.github/workflows/upload-asset.yml` | Manual asset uploader can create/update GitHub Releases, commit assets into repository directories, or comment on issues/PRs; grants contents/issues write. | Multi-destination publication control plane. Validate artifact provenance/digest before upload; keep release/repository/comment writes separate from the build workspace. |
| `.github/workflows/upstream-commits.yml` | Scheduled/workflow-run/manual upstream contribution tracker grants contents/PR write and OIDC permissions; uses sync credentials to process upstream commit activity. | Upstream contribution and PR/repository control plane. Any patch validation can be isolated, while upstream write/PR creation remains separate. |
| `.github/workflows/upstream-prs.yml` | Scheduled/workflow-run/manual upstream PR synchronization grants contents/PR write and uses sync credentials. | Upstream PR synchronization control plane. |
| `.github/workflows/rate-limit-rerun.yml` | Scheduled/manual recovery workflow has Actions write permission and retries failed/rate-limited jobs via GitHub API. | Workflow retry/dispatch control plane. Do not run retry orchestration inside a workload guest. |
| `.github/workflows/rate-limit-status.yml` | Reads GitHub/GitLab rate-limit state after retries or on manual request. | Read-only control-plane telemetry. |
| `.github/workflows/pin-workflows.yml` | Scheduled/manual action pin ratchet updates pinned SHA references, creates commits/branches and PRs with contents/PR write. | Supply-chain policy/repository mutation control plane. Candidate SHA analysis may be isolated, but ratchet writes remain a reviewed publisher action. |
| `.github/workflows/list-chromium-repos.yml` | Manual GitLab repository inventory using a GitLab sync token. | Read-only control-plane inventory. |
| `.github/workflows/branch-hygiene-report.yml` | Scheduled/manual branch hygiene report with contents read. | Read-only control-plane reporting; any cleanup action must remain a separate explicit operation. |

### Admission and side-effect notes

- Issue-comment vouch management is a privileged command surface; authenticate the commenter and authorize each operation independently of comment text.
- Retry, dispatch, release upload, upstream PR processing, CODEOWNERS/vouch changes, and action pin updates are control-plane writers, not generic Incus+BDFS workloads.
- No trust registry or CODEOWNERS change, upstream contribution, PR sync, release upload, rate-limit retry, workflow dispatch, or branch cleanup was performed during this audit.


## Default-branch workflow coverage reconciliation (2026-12-27)

A direct enumeration of `.github/workflows/` on `main` returned **200 YAML workflow files**. A filename-level comparison against the earlier inventory found 83 files not explicitly named there. The following source-level triage closes that filename-accounting gap. Classifications are about the workflow's orchestration/control-plane role versus a separable workload payload; they do **not** assert that any workflow currently runs inside Incus or uses a BDFS namespace.

| Workflow | Observed role / classification |
|---|---|
| `add-mirror-repo.yml` | Repository/mirror creation script; privileged repository mutation control plane. |
| `agnostic-reviewer-evidence.yml` | Offline reviewer-evidence regression tests; validation workload candidate, not an Incus runtime proof. |
| `bdfs-dev-btrfs.yml`, `bdfs-dev-dwarfs.yml`, `bdfs-dev-overlay.yml` | `bdfs-native` environment and privileged host backend/workspace operations; host lifecycle exception, not proven Incus+BDFS isolation. |
| `book-export.yml` | MkDocs/Pandoc/book rendering and artifact generation; build workload candidate. Artifact upload remains a separate publication action. |
| `btrfs-devel-sync.yml` | Upstream branch synchronization; source/ref mutation control plane. |
| `bugzilla-failure-report.yml`, `bugzilla-milestone-ship.yml` | External Bugzilla issue/milestone writes; integration/publication control plane. |
| `cancel-stale-runs.yml` | Cancels GitHub Actions runs; Actions control-plane mutation. |
| `check-gitlab-sync.yml` | GitHub/GitLab synchronization status observation; read-only control-plane audit. |
| `check-ooc-ci.yml`, `check-shell-tools-ci.yml` | External CI status observation; read-only control-plane checks. The OOC workflow exposes an optional rate-limit rerun path, which must remain a separately authorized Actions mutation. |
| `ci.yaml` | ShellCheck, unit tests and profile validation; portable validation workload candidate. |
| `cleanup-branches.yml` | Stale branch cleanup; destructive repository mutation control plane. |
| `clear-notifications.yml` | Clears account/repository notifications; provider mutation control plane. |
| `critical-deploy-all.yml`, `critical-deploy-github-ooc.yml`, `critical-deploy-github-osp.yml`, `critical-deploy-gitlab.yml`, `critical-deploy.yml` | Multi-forge deployment and mirror/publication orchestration with sentinel/quota stages; privileged deployment control plane. |
| `critical-deploy-stub.yml` | Non-functional deployment template; no workload adoption. |
| `flush-active-watchdog.yml` | Clears/repairs active flush sentinel state; privileged lifecycle control plane. |
| `flush-lifecycle.yml` | Coordinates flush modes, sentinel and lifecycle stages; queue/runner lifecycle control plane. Any build payload must be separately admitted. |
| `forge-readme-parity.yml` | README parity/profile-link audit and report artifact; static analysis workload candidate, no repository writer shown in the audited steps. |
| `fork-neon-repos.yml` | Imports/forks repositories; repository creation and source-control mutation. |
| `full-chain-flush.yml` | Multi-stage source preparation, mirror and flush orchestration with live/rehearsal/plan modes; privileged control-plane workflow, not a generic workload guest. |
| `generate-book-pages.yml` | Generates book pages and optionally commits/publishes them; rendering is a workload candidate, repository write is a separate publisher. |
| `gl-storage-scan.yml` | GitLab storage observation/scan; read-only audit candidate, subject to source/transitive-script verification. |
| `inject-badges.yml`, `inject-motto.yml` | Generates and injects repository metadata/assets; transformation can be isolated, repository writes remain a separate publisher. |
| `labeler.yml` | PR label writer is explicitly disabled; no label mutation occurs in the current workflow. |
| `list-active-runs.yml` | Lists active workflow runs and emits a summary; read-only control-plane telemetry. |
| `lts-readmes.yml` | LTS README standardization across repositories; content generation can be isolated, commits/pushes are repository-writer actions. |
| `manage-repo-settings.yml` | Repository settings drift check/apply; provider administration control plane. |
| `mirror-osp-to-gitlab.yml`, `mirror-osp-to-ooc.yaml`, `mirror-osp-to-ooc.yml`, `mirror-to-osp.yml`, `mirror.yaml` | Cross-forge/repository mirror synchronization; source/ref mutation and propagation control plane. |
| `mirror-readme-audit.yml` | Audits mirror README parity and uploads a report artifact; read-only audit workload candidate. |
| `org-storage-maintenance.yml` | Organization storage maintenance; privileged organization/provider administration. |
| `pr-automation.yml` | Current PR automation is deferred/read-only; no writer operation is enabled. |
| `pr-gate.yml` | PR admission/health gate; read-only control-plane decision and validation. |
| `pr-lifecycle-guard.yml` | PR lifecycle/queue management; control-plane mutation when its guarded queue-clear path is admitted. |
| `provision-maintenance.yml` | Provisions GitLab maintenance schedules; external provider configuration mutation. |
| `queue-manager.yml` | Queue admission/management; control-plane mutation, not guest workload execution. |
| `quota-monitor.yml` | Quota observation and governor state; control-plane telemetry. |
| `quota-reserve.yml` | Reserves/updates quota state; control-plane mutation. |
| `readme-subsystem-status.yml` | Audits README subsystem chain/Pages and uploads evidence; read-only audit workload candidate. |
| `readme-subsystem.yml` | Validates README subsystem and has cross-port/publish stages; validation/rendering can be isolated, credentialed cross-repository writes remain control plane. |
| `readme-updater-validation.yml` | README updater tests/validation; portable validation workload candidate. |
| `rebase-lts.yml`, `rebase-prs.yml` | Rebases/pushes branches or PR heads; repository mutation control plane. |
| `refresh-notebooklm-auth.yml` | Refreshes NotebookLM browser authentication; credential/session operation, never a general workload namespace. |
| `resolve-failures.yml` | CI failure scan/recovery with optional retry path; diagnosis may be isolated, Actions retries and workflow changes are control-plane mutations. |
| `rotate-token.yml` | Rotates provider secrets and performs post-rotation cleanup; credential operation, explicitly outside generic runner workloads. |
| `setup-dashboard-vars.yml` | Writes repository variables; provider configuration mutation. |
| `setup-osp-mirrors.yml` | Reconciles organization refs and mirror workflow configuration; provider/repository administration. |
| `support-bundle.yml` | Collects and sanitizes diagnostics, with optional HTTP delivery; collection/inspection may be isolated, egress and delivery require a separate explicit boundary. |
| `sync-eggs-docs-to-book.yml` | Copies/synchronizes documentation across repositories; content transformation can be isolated, cross-repository writes remain publisher/control plane. |
| `sync-forks.yml`, `sync-fsa-forks.yml`, `sync-from-gitlab.yml`, `sync-to-gitlab-variant.yml` | Fork/source synchronization across providers; repository/ref mutation control plane. `sync-from-gitlab.yml` is marked deprecated in favor of the canonical Git-platform sync workflow. |
| `sync-kde-groups-mirrors.yml`, `sync-kde-neon-mirrors.yml`, `sync-pieroproietti-forks.yml`, `sync-pieroproietti-gl-forks.yml`, `sync-upstream-mirrors.yml` | Upstream/group mirror synchronization; repository/ref mutation and mirror propagation control plane. |
| `sync-ona-projects.yml` | Enumerates and reconciles Ona project state; API inventory is read-only, any project mutation remains a provider control-plane action. |
| `sync-shell-tools.yml` | Vendor synchronization; source/ref and repository mutation control plane. |
| `token-health.yml` | Credential health observation; read-only security/control-plane telemetry. |
| `track-agent-costs.yml` | Records agent session cost/accounting; control-plane accounting and budget data. Agent execution itself is a separate workload. |
| `uaa-vendor-containment.yml` | Runs loopback/CGI deployment-containment tests; portable security-validation workload candidate. |
| `update-book-index.yml` | Generates book pages/index and optionally writes changes; generation is a workload candidate, repository publication is separate. |
| `update-quota-costs.yml` | Computes and optionally updates quota-cost registry; computation is a workload candidate, registry write is a control-plane mutation. |
| `update-workflow-triggers-doc.yml` | Generates and optionally updates workflow trigger documentation; generation is a workload candidate, repository write is separate. |
| `upstream-workflow-proposal.yml` | Proposes upstream workflow changes; analysis may be isolated, branch/PR creation remains repository control plane. |
| `validate-config.yml` | Schema, workflow, registry and policy validation; portable validation workload candidate. |
| `validate-readme-render.yml` | README render/mobile and cross-repository checks; rendering/tests are workload candidates, remote reads/writes remain separate. |
| `vouch-check-pr.yml` | Read-only trust-review intake; control-plane admission check. |
| `xnulinux-evidence-gate.yml` | Offline evidence reconciliation tests are a validation workload candidate; its optional authenticated evidence collection is a separately gated provider-read operation. |

### Coverage and qualification notes

- This reconciliation names all 200 workflow YAML files: 117 already explicitly listed in earlier inventory sections plus these 83 previously unlisted filenames.
- The 83 additions received source-level triage from their workflow definitions. This closes the **workflow-filename coverage gap**, not the deeper audit: reusable workflows, every job's complete script call graph, dynamic dispatch, composite actions, external scripts and indirect callers still require transitive inspection.
- A classification of "workload candidate" means only that a portable payload could be executed in Incus+BDFS after immutable source/toolchain/image pins, namespace-manifest handoff, least-privilege credentials, artifact provenance and #1011 authorization are implemented. It is not evidence of present Incus+BDFS adoption.
- Provider mutations, credentials, mirror propagation, branch/PR writes, queue/quota/runner lifecycle, retries, deployments, releases and external publication remain control-plane operations and are not moved into a general-purpose guest by this inventory.
- No workflow was dispatched, retried, cancelled, provisioned, or otherwise executed as part of this reconciliation.


## Targeted transitive/source audit addendum (2026-12-29)

This pass inspected the current default-branch source for the following high-impact scripts/workflows and the pinned executor integration. It adds execution details that are not safely inferable from workflow filenames or runner labels.

| Source | Directly observed behavior | Updated classification / action |
|---|---|---|
| `scripts/auto-merge-prs.sh` | The legacy script can enable GitHub native auto-merge (`gh pr merge --auto`) or directly merge after polling; its poll path can also call the PR update-branch endpoint when a PR is behind. It scopes bot-authored PRs and explicitly labelled PRs into its candidate set, and branch deletion defaults to true. | Privileged merge/branch mutation control plane. The fact that current auto-merge workflows are disabled does not make this script inert. Do not invoke it, schedule it, or add a caller without a separate authorization decision. Preserve the corrected `AGENTS.md` warning. |
| `.github/workflows/runner-status.yml` | The workflow writes/updates the repository Actions variable `FORGE_CAPACITY_GITHUB` from an observed capacity snapshot, then invokes `scripts/runner-status.sh` with `SYNC_TOKEN`. It has a `workflow_dispatch` dry-run input, but the workflow-run path uses its non-dispatch defaults. | Capacity observation plus provider-state writer, not strictly read-only. Keep it in the FSA control plane and under #1015; do not place its forge credential in a BDFS workspace. |
| `.github/workflows/bdfs-package.yml` | Real packaging is selected onto `bdfs-native` unless manual dispatch explicitly sets `dry_run=true`; the default manual `dry_run` is false. The job has `contents: write`, can invoke the BDFS export adapter with backend `incus`, uploads an artifact, and has an optional release-asset upload path. Detecting an `incus` executable or using the `bdfs-native` label does not bind a declared Incus profile, immutable image, BDFS namespace manifest, or runtime identity. | Split the package/export payload from artifact/release publication. Before treating it as an Incus+BDFS workload, require the shared profile and manifest handoff plus verified runtime evidence. Keep release upload and repository/provider write authority outside the workload guest. |
| BDFS `ci/runner-config.toml` vs `ci/runner-host-setup.md` | The TOML template documents the Docker executor with `privileged = true`, host `/dev`, and Docker socket mounts. The setup guide instead describes a custom Incus executor and registers tags `privileged,self-hosted,incus`; it applies a BDFS privileged Incus profile. | This is a material configuration/documentation split, not merely naming drift. BDFS must decide whether the Docker template is legacy or a separate runner class, then align setup, tags, profile selection and CI job routing. Do not silently rewrite or apply either host configuration from FSA. |
| Pinned GitLab Enhanced Incus executor `runtime/incus/runner/prepare.sh` | Creates an ephemeral Incus container per job, but selects `INCUS_RUNNER_PROFILE` with a default profile, accepts a per-job image override, otherwise uses mutable `gitlab-enhanced/ci-base:latest` or falls back to `ubuntu:24.04`. If the helper is absent, it downloads the mutable S3 `latest` helper URL; an unsupported guest architecture falls back to amd64. It does not materialize or verify a BDFS blended namespace or manifest digest. | A real Incus custom executor exists, but it is not yet a qualified Incus+BDFS executor. Pin image and helper digests, reject unsupported architecture rather than silently substituting, validate profile allowlists, and implement BDFS namespace/manifest handoff and cleanup evidence before routing eligible workloads. |
 
### Consequences for the integration sequence

1. Treat FSA capacity reporting and all merge/branch/provider writers as control-plane operations; they are not candidates for general Incus+BDFS guest execution.
2. Treat `bdfs-package.yml` as an unqualified workload candidate until it consumes a declared immutable execution profile and BDFS manifest identity. Keep release publication as a distinct authorized publisher.
3. Reconcile BDFS runner configuration at the BDFS owner boundary. The FSA contract must consume the chosen adapter/profile rather than changing privileged host settings.
4. Keep the GitLab Enhanced executor in a non-qualified state until immutable image/helper inputs, architecture/profile admission, BDFS namespace verification and evidence-preserving cleanup are implemented and tested.
5. No script was invoked, no workflow was dispatched, no runner was registered/provisioned, and no Incus host or BDFS storage was changed during this pass.
