# Reusable Workflow and Transitive Control-Plane Audit

**Audit ref:** `91998e02138594bea42abbd28ea53ba4baa0a6ae`  
**Repository:** `Interested-Deving-1896/fork-sync-all`  
**Date:** 2027-01-01  
**Purpose:** classify reusable workflow boundaries and their authority before any runner/build payload is migrated to Incus + BDFS.

This is a source-level audit. It does not execute workflows, dispatch jobs, mutate provider state, or qualify a live Incus/BDFS runtime. The findings below are based on the workflow definitions at the audit ref. The caller search is positive evidence, not a proof that every dynamic, external, or configuration-driven caller has been enumerated.

## Findings

| Workflow | Observed authority / behavior | Execution classification |
|---|---|---|
| `.github/workflows/pre-mirror-ci-gate.yml` | Declares `actions: write`; receives `SYNC_TOKEN`; performs quota preflight and runs `scripts/pre-mirror-ci-gate.sh`. The script path is designed to dispatch `resolve-failures.yml` when failures are found, unless dry-run is selected. | **FSA control plane.** Keep quota admission, resolver dispatch, and mirror blocking outside a general BDFS namespace. A separately identified read-only CI inspection payload may be isolated later. |
| `.github/workflows/verify-mirror-integrity.yml` | Uses GitHub and GitLab credentials to compare default-branch heads for configured mirror pairs. Workflow permissions are read-only, but it has cross-provider credential access. | **Control-plane verification.** Not a build workload. Keep provider credentials outside BDFS; any future comparison worker must receive bounded, immutable evidence inputs. |
| `.github/workflows/post-flush-prep.yml` | Runs post-flush verification, quota preflight, and queue-health checks; the quota preflight can write quota state when not in dry-run mode. | **Control-plane verification/telemetry.** Do not treat it as a portable build payload. Separate any pure report computation from provider reads/writes. |
| `.github/workflows/verify-fork-integrity.yml` | Uses fork-parent/upstream metadata and quota admission; may inspect managed-mode configuration and compare fork/upstream refs. | **Control-plane verification.** A read-only git comparison could be a future isolated task, but provider access and admission stay outside the namespace. |
| `.github/workflows/pr-lifecycle-guard.yml` | Declares `actions: write`; checks API quota; optional `clear_queue` invokes `scripts/queue-manager.sh`, which can cancel queued runs. It is called as a reusable workflow with inherited secrets in documented examples. | **Privileged FSA control plane.** Queue inspection and cancellation are not build payloads. Keep cancellation behind its own #1011 authorization decision; do not pass Actions-write credentials to Incus/BDFS jobs. |
| `.github/workflows/resolve-failures.yml` | Dispatch-only workflow with `contents: write` and `issues: write`; scans repositories and runs failure resolution, including potential committed fixes. | **Privileged repair control plane.** Not a general-purpose CI worker. Any future AI diagnosis may be split into a credential-free proposal task; commit/issue writes require independent authorization. |
| `.github/workflows/mirror-parity-contract.yml` | Downloads a pinned MPEF source revision and runs offline unit/schema/invocation tests plus a deterministic fixture. Explicitly does not collect live provider data or produce a real parity verdict. | **Offline validation candidate.** Its test payload can be considered for Incus+BDFS only after immutable environment/input and namespace-manifest contracts are supplied. It is not live mirror-parity evidence. |

## Caller and transitive-path observations

- `full-chain-flush.yml` is an orchestration workflow with `actions: write`, `SYNC_TOKEN`, quota admission, and child workflow dispatch/wait operations. Its stage dispatcher and queue/capacity controls remain in the FSA control plane.
- `pre-mirror-ci-gate.yml` explicitly supports `workflow_call`, `workflow_dispatch`, and a `workflow_run` event. Its workflow-run path is report-oriented; the full-chain caller can use the reusable path with caller-supplied inputs.
- `pr-lifecycle-guard.yml` is a reusable workflow. Its `clear_queue` input is a consequential capability, not merely a health check. Callers must pass `false` unless a distinct queue-mutation authorization is present.
- `verify-mirror-integrity.yml` and `post-flush-prep.yml` expose reusable-call interfaces. Their reusable form does not turn provider verification or queue/quota access into build payload.
- `verify-fork-integrity.yml` is also reusable and has scheduled, manual, and workflow-run entry paths. Its read-only git comparison can be isolated in principle, but the current workflow is not an Incus/BDFS implementation.
- `resolve-failures.yml` is not a reusable workflow. The pre-mirror resolver path and the separately documented REST-dispatch caller must be treated as explicit dispatch boundaries.
- The repository search found references to the legacy `scripts/auto-merge-prs.sh` in documentation/tests and the script itself; it did not establish an active workflow caller. This is not proof that dynamic or external invocation is impossible. Keep the script uninvoked absent separate merge authorization.

## Incus + BDFS routing rules reaffirmed

1. Candidate payloads are limited to isolated build, test, package, scan, or deterministic analysis work.
2. Before execution, bind immutable source, image, toolchain, dependency, and input digests; a declared BDFS namespace manifest and digest; target architecture; resource limits; and provenance.
3. The executor must verify the manifest and image before launch, reject unsupported architectures rather than silently substituting another architecture, and emit cleanup evidence.
4. FSA retains workflow dispatch, queue/quota/capacity admission, run polling/adoption/cancellation, provider credentials, PR/issue writes, mirror operations, and release/deployment authority.
5. Do not pass `SYNC_TOKEN`, `GITLAB_SYNC_TOKEN`, Actions-write credentials, queue mutation capability, or provider-writer credentials into general BDFS namespaces.
6. #1011 authorization must be bound to the exact operation, repository/project, ref/head, input digest, and intended effect. Dry-run flags, loop guards, labels, or quota admission are not authorization.

## Remaining qualification gaps

- No authorized disposable Incus host/project or live provider was available during this source audit.
- The existing IES lifecycle fake validates contracts only; it does not prove real Incus create/start/stop/cleanup behavior.
- BDFS still needs the verified workspace/image and blended-namespace manifest handoff.
- The pinned GitLab Enhanced executor still needs immutable image/helper pinning, architecture rejection, profile allowlisting, BDFS manifest handoff, and cleanup evidence.
- This audit does not prove exhaustive dynamic call-graph coverage across shell, Python, composite actions, generated config, external automation, or all GitLab pipelines.

## Acceptance status

**Source audit addendum complete for the listed reusable workflows. Runtime qualification and exhaustive transitive caller coverage remain open.** No workflow was dispatched or retried, no queue was changed, and no provider/host configuration was modified by this audit.
