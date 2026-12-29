# Incus + BDFS runner integration: transitive dispatch audit (2026-12-29)

Parent: [FSA #1655](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1655)  
Related implementation: [PR #1657](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1657)  
Primary inventory: [incus-bdfs-runner-workflow-inventory.md](incus-bdfs-runner-workflow-inventory.md)

This is a targeted source-level follow-up to the 200-workflow filename inventory. It records reusable-workflow and indirect dispatch paths found by repository code search and direct source inspection. It is not a complete whole-repository call graph: GitHub code search is indexed/default-branch scoped, dynamic shell/config invocation can evade textual search, and external callers are not covered.

## Reusable workflow boundary

- `.github/workflows/pr-lifecycle-guard.yml` is a `workflow_call` reusable workflow. It runs on `ubuntu-latest`, requests `actions: write` and `contents: read`, and reads the API quota using `SYNC_TOKEN`.
- Its optional `clear_queue` input invokes `scripts/queue-manager.sh` with `DRY_RUN` controlled by caller input. The queue-clear path can cancel queued runs; this is a control-plane mutation, not a build workload.
- Direct source search identified `.github/workflows/ota-release.yml` as an actual reusable-workflow caller in the current indexed source. Its invocation sets `clear_queue: false`. Historical changelog/workflow documentation also names Upstream PRs and Rebase PRs, but the targeted current source search did not independently establish those as active call sites. Treat those references as historical/documentary until separately verified.
- The reusable guard is therefore not an Incus+BDFS workload. Its quota observation remains hosted orchestration; queue cancellation must stay under its existing authorization boundary.

## Dispatch helper and indirect callers

Direct source search identified these callers of `scripts/dispatch-and-wait.sh`:

| Caller | Observed use | Classification |
|---|---|---|
| `scripts/flush-stage-dispatch.sh` | Resolves a flush-stage target and passes workflow, repository, capacity slots and inputs to the dispatch helper. | Forge workflow dispatch/control plane. |
| `scripts/critical-deploy.sh` | Dispatches configured workflows in wait mode or fire-and-forget mode. | Privileged deployment/workflow control plane. |
| `scripts/onboard-repo.sh` | Dispatches `add-mirror-repo.yml` and uses the helper from a Python subprocess for onboarding follow-up. | Repository onboarding/mirror control plane. |
| `scripts/pre-mirror-ci-gate.sh` | Dispatches `resolve-failures.yml` with `dry_run=false` for failing repositories. | CI remediation dispatch/control plane; not read-only and not a guest build. |

The helper itself requires a GitHub token with Actions write access, validates inputs, resolves quota/capacity admission, can adopt an existing child run, dispatches a workflow, polls its completion, and has optional cancellation/retry controls. Its default path is a provider-side workflow dispatch. It must remain in the forge control plane; only a child workflow's separately identified build/test payload is an Incus+BDFS candidate.

Other dispatch-adjacent surfaces found in the same audit:

- `scripts/dispatch-and-wait.sh` is not the only dispatch implementation. `scripts/flush-stage-dispatch.sh`, `scripts/critical-deploy.sh`, `scripts/onboard-repo.sh`, and `scripts/pre-mirror-ci-gate.sh` are concrete helper callers; config-driven onboarding/bootstrap lists may add targets at runtime.
- `fsa-api/core/adapters/deployments/dispatch.sh` contains a fail-closed plan-only guard: `DRY_RUN` defaults to true, and live dispatch returns HTTP 403 because verified #1011 authorization is not integrated at that provider-writer boundary. The subsequent live-dispatch implementation is textually present after an unconditional `exit 0`, so it is unreachable in the current source path. Do not remove or bypass this guard as part of runner migration.
- `scripts/dispatch-and-wait.sh` and these callers are orchestration, not workload payloads. Do not place forge credentials, Actions write tokens, queue cancellation, dispatch, run cancellation, or provider mutation inside general BDFS namespaces.

## Runner substrate implications

1. Keep quota, queue, capacity admission, workflow dispatch, polling, adoption, cancellation and provider writes in the FSA control plane under #1011 and the canonical #1015/#1175 ownership.
2. A child workflow can be routed to Incus+BDFS only for the eligible build/test/agent/package payload after the execution profile, exact Incus identity, BDFS namespace/manifest digest, provenance and cleanup evidence are available.
3. Do not move an entire caller workflow into Incus simply because it invokes a build. Split the control-plane dispatcher from the guest workload and pass only bounded, non-secret workload inputs.
4. Config-driven workflow names, shell wrappers, Python subprocess calls and event-driven triggers remain part of the transitive audit. Search results are evidence of positive callers, not proof that the enumerated callers are exhaustive.
5. No dispatch helper, queue manager, critical deploy, onboarding, mirror, cancellation, workflow, runner registration or host operation was invoked during this audit.

## Exact-head validation observation

For PR #1657 head `4882eb6d379ec6a229394658a6098eaf5d499fb8`, the GitHub PR-event run query returned:

| Workflow | Run ID | Result |
|---|---:|---|
| Validate Config | 52568022011 | success |
| PR Automation | 52568021949 | success |
| PR Gate | 52568021990 | success |
| Vouch Check PR | 52568021931 | success |
| xnulinux Evidence Gate | 52568022007 | success |
| PR Labeler | 52568021953 | skipped |

The combined commit-status endpoint returned no legacy status entries; the workflow-run results above are the available evidence. These checks validate the current repository/contract gates only. They do not establish a live Incus provider, BDFS namespace handoff, or real guest execution.

## Remaining qualification blockers

- IES still needs a qualified live Incus provider and adapter conformance evidence (tracked by IES #24).
- BDFS still needs the canonical namespace/image/manifest handoff and artifact-feeder qualification (tracked by BDFS #108).
- The BDFS runner configuration/documentation discrepancy and the pinned GitLab executor's mutable image/helper inputs, architecture fallback and missing BDFS manifest binding remain unresolved.
- No authorized disposable Incus host/project has been supplied for real-provider qualification. Fake/offline tests cannot substitute for that evidence.
- The broader 200-workflow inventory still needs systematic job-level and dynamic/transitive caller reconciliation. This tranche narrows the control-plane boundary but does not close that audit.

No default-branch write, merge, reviewer request, workflow dispatch/retry/cancel, runner registration/provisioning, credential change, mirror propagation, release, deployment, live Incus mutation, or BDFS storage/namespace write was performed.
