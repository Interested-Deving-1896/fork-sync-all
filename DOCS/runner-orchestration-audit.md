# Runner orchestration baseline audit

**Audit date:** 2026-11-26  
**Repository:** `Interested-Deving-1896/fork-sync-all`  
**Scope:** Read-only inspection of the canonical repository's default branch. This is a baseline, not a claim that every workflow job has been fully classified.

## Executive findings

The repository already has useful queue and capacity governance. The next step is to connect those systems through explicit execution contracts and deterministic placement plans, not to build a second queue or immediately move workflows to self-hosted runners.

| Area | Observed baseline | Gap / implication |
|---|---|---|
| Workflow inventory | 195 files were listed under `.github/workflows/` on the audit date | File count is not job count; reusable workflows, matrices, conditional jobs and embedded workflows require job-level parsing |
| Default hosted runner | Search results show extensive `ubuntu-latest` usage | Hosted runner remains the default; do not migrate it automatically |
| Specialized BDFS runner | `bdfs-dev-btrfs.yml` uses `bdfs-native` and the `bdfs-native` environment | This is a privileged, environment-gated workload and must remain isolated pending a dedicated trust/resource contract |
| Architecture-specific self-hosted build | `build-selfhosted.yml` declares `self-hosted` plus an architecture label; its job condition targets `OSPF1896/xanmod-unified-kernel` | The workflow file exists in FSA, but its condition means it is not evidence that the canonical FSA repository currently executes that job |
| Runner status | `runner-status.yml` and `scripts/runner-status.sh` observe queue depth and assigned/in-progress runs | Useful operational signal; does not identify CPU, RAM, disk or accelerator capacity per runner |
| Forge capacity | `scripts/forge-capacity-observe.py`, `config/forge-capacity.yml` and `scripts/forge-capacity-manager.py` normalize provider capacity, freshness/confidence and admission | Admission slots are not a resource scheduler; unknown/stale observations must not increase capacity |
| Queue lifecycle | `scripts/queue-manager.sh`, `queue-manager.yml`, quota reserve and flush lifecycle already coordinate queue protection and priority | Runner orchestration must integrate with these controls, not duplicate queue ownership |
| Fleet control plane | `DOCS/fleet-engine.md`, `schema/fleet-engine.schema.json`, `config/fleet-engine.json` define a provider-neutral, audit-only Fleet Engine | Runner Manager should be a domain capability coordinated by the existing control plane, not a competing fleet control plane |

## Verified examples

- `.github/workflows/runner-status.yml` runs its reporting job on `ubuntu-latest`; it has read-oriented Actions/contents permissions and updates the existing forge-capacity snapshot variable through its workflow.
- `.github/workflows/bdfs-dev-btrfs.yml` runs on `bdfs-native`, binds the `bdfs-native` environment, and can invoke a privileged BTRFS workspace operation when `dry_run` is false. It must not share a general-purpose untrusted workload pool.
- `.github/workflows/build-selfhosted.yml` requires `self-hosted` plus `x86-64` or `arm64`, and its job condition targets `OSPF1896/xanmod-unified-kernel`. The file is present in the FSA repository but is not a live FSA-runner inventory record.
- `scripts/runner-status.sh` reports in-progress/queued runs and queue age; it deliberately avoids an expensive per-repository fallback when the org-level Actions endpoint is unavailable.
- `scripts/forge-capacity-manager.py` performs local normalization/admission decisions without network calls. It is not a runner provisioner or a CPU/RAM/disk scheduler.

## Proposed execution model

1. **Runner Manager Engine** owns declarative runner profiles, pool membership, runner identity/owner, leases, lifecycle, health and reconciliation.
2. **Load Balancing Engine** computes deterministic placement from eligible profiles and trusted observations. Compatibility and security constraints are hard filters; utilization and fairness are optimization inputs.
3. **Existing queue/capacity services** remain authoritative for admission, quota reserves and queue lifecycle. The new engines consume their normalized evidence and avoid shadow state.
4. **Fleet Engine / Pipeline Engine** coordinate plans and dependencies. A placement decision is not permission to dispatch or mutate.
5. **Fail-Closed admission** remains the gate for consequential dispatch, credentials and side effects.

## Initial profile taxonomy

- `general-hosted`: ordinary low-risk CI on provider-hosted runners.
- `git-operations`: bounded Git transport and repository inspection.
- `build-linux-x86_64` / `build-linux-arm64`: architecture-specific compilation.
- `filesystem-isolated`: storage/filesystem work with explicit mount and path boundaries.
- `bdfs-native-isolated`: BDFS host operations; dedicated trust boundary and environment approval.
- `security-isolated`: security-sensitive analysis with restricted credentials/network.
- `documentation-analysis`: CPU-light documentation, metadata and static analysis.

These are profile definitions for planning. They do not assert that corresponding runner instances currently exist.

## Gaps before live placement

- A complete YAML-aware inventory of every workflow **job**, including matrices, reusable workflows, nested workflow files and conditional execution.
- Explicit owner, trust boundary, lifecycle, network policy and credential scope for every runner instance.
- Measured CPU, memory, disk, accelerator and concurrency observations with freshness/confidence metadata.
- Engine-to-profile contracts, including side-effect class, timeout, retry/idempotency and resource envelope.
- Deterministic placement simulation with no-overcommit, starvation/fairness, hysteresis and stale-observation tests.
- Ephemeral runner provisioning, patching, cleanup and recovery evidence before any production routing migration.

## Guardrails

- Missing or unknown contract => `unassigned`; do not silently fall back to a more privileged runner.
- Unknown/stale capacity => defer or use an explicitly declared safe hosted fallback; never count unknown capacity as available.
- Never schedule untrusted pull-request code on a privileged persistent runner.
- No credentials, runner labels, environments, workflow routing or provisioning are changed by this audit.
- Keep API quota and compute capacity as separate resource dimensions.
- A provider accepting a dispatch is not proof that the workload completed; require verified postconditions.

## Implemented plan-only foundation in PR #1173

The draft branch adds these read-only components:

- `scripts/runner-workflow-inventory.py` inventories workflow YAML files and job definitions, including nested `workflows/` directories. It records `runs-on`, reusable-workflow references, conditions, dependencies, environment, permissions, concurrency, timeout, matrix dimensions, actions, containers and services. It deliberately marks every job `unassigned`; static declarations are not execution authorization.
- `scripts/runner-placement-plan.py` consumes the profile catalogue plus explicit JSON contract and runner-observation snapshots. It produces deterministic `place` / `defer` decisions and reason codes. It enforces freshness, trust/isolation compatibility, declared network/side-effect boundaries, resource fit and concurrency. It never dispatches, provisions, reserves, or persists runner state.
- `tests/test_runner_workflow_inventory.py` and `tests/test_runner_placement_plan.py` cover inventory parsing, reusable-workflow references, matrix estimates, malformed YAML, stale/future capacity, incomplete resource observations, concurrency/no-overcommit, mutation approval, repeatable plan cycles and deterministic request ordering.
- `config/runner-profiles.yml` contains eight desired profiles. It is a declaration of intended classes, not a live inventory.

Example read-only commands from the repository root:

```bash
python3 scripts/runner-workflow-inventory.py --output /tmp/fsa-runner-workflows.json
python3 scripts/runner-placement-plan.py \
  --profiles config/runner-profiles.yml \
  --contracts /path/to/contracts.json \
  --runners /path/to/runner-observations.json \
  --now 2026-11-26T18:00:00Z
```

Both commands are report/plan-only. The placement simulator requires explicit timestamped observations; unknown or stale capacity is deferred. No generated inventory or sample runner observation is represented as live production evidence.

## Observation integration boundary (verified)

The existing `scripts/forge-capacity-observe.py` and `scripts/runner-status.sh` produce **aggregate pool** signals: configured concurrency ceiling, assigned/running job counts, queued work, age, scope, source, confidence and observation timestamp. They do not expose a per-runner identity plus measured CPU, memory, disk, accelerator, isolation and per-runner concurrency snapshot.

Consequently, these aggregate values cannot safely be expanded into the per-runner records required by `scripts/runner-placement-plan.py`. Doing so would fabricate resource capacity and could overcommit or cross a trust boundary. The current integration therefore remains an explicit handoff: aggregate admission stays with Forge Capacity Governor; placement remains plan-only and requires independently sourced per-runner observations. No API quota value is treated as compute capacity.

The plan-only simulator also has no durable queue/reservation state. Its repeated-cycle test proves deterministic repeatability, **not** starvation freedom or production fairness. Reservation-aware aging, fairness and hysteresis remain blocked until an authoritative queue/lease input and a trusted observation source are defined. No live routing or runner mutation is enabled.

## Remaining implementation sequence

1. Provide a trusted per-runner observation source with identity, owner, profile, trust/isolation, measured resources, concurrency and freshness/confidence.
2. Add reservation-aware multi-cycle fairness/starvation and hysteresis after the authoritative queue/lease contract is available.
3. Execute the workflow inventory in CI and publish its machine-readable output as a reviewable artifact, distinguishing file count, job-definition count, matrix estimates and reusable-workflow calls.
4. Pilot a reproducible low-risk workload on an isolated ephemeral runner only after separate infrastructure and credential review.
5. Integrate with Pipeline/Fleet coordination after dry-run and real-run evidence; expand incrementally.
