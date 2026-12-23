# Full Pipeline Contract

## Purpose and terminology

**Full Pipeline** is the functional workflow group in FSA. It is a family of related orchestration, execution, recovery, and observability workflows. It is not one workflow run, and membership in this group does not mean that every member is executed in every pipeline run.

**Full Chain Flush** is one specific, substantial operation within that family. It executes the ordered repository-maintenance and mirror-chain workload. It is not a synonym for the Full Pipeline group.

Use these terms precisely in workflow names, dispatch inputs, run summaries, quota accounting, documentation, and issue reports.

## Workflow roles

| Role | Workflows | Contract |
|---|---|---|
| Canonical lifecycle coordinator | `flush-lifecycle.yml` | Owns the normal lifecycle, quota reservation/checkpoints, protected-pipeline lease, stage dispatch, and cleanup. |
| Preparation stage | `pre-flush-prep.yml` | Performs pre-flight preparation and validation. When configured to continue, it hands off to the lifecycle coordinator; when called by the coordinator, the handoff is disabled to avoid recursion. |
| Main execution operation | `full-chain-flush.yml` | Runs the ordered flush workload: source preparation, README/repository maintenance, mirror operations, CI checks, verification, documentation publishing, and final validation. |
| Verification stage | `post-flush-prep.yml` | A required verification stage inside Full Chain Flush (currently stage 18), unless an explicitly selected partial-run input skips it. |
| Emergency recovery entrypoints | `critical-deploy.yml`, `critical-deploy-all.yml`, `critical-deploy-github-ooc.yml`, `critical-deploy-github-osp.yml`, `critical-deploy-gitlab.yml` | Independently dispatched recovery/fast-lane workflows. They are not ordinary stages of the canonical lifecycle and are not prerequisites for its success. |
| Recovery support | `flush-active-watchdog.yml` | Repairs stale lifecycle-lease state after relevant runs complete. It supports reliability; it is not a flush stage. |
| Observability | `pipeline-telemetry.yml` | Collects and reports run/job/step telemetry. It observes pipeline execution; it is not part of the mirror/flush workload's success path. |
| Template only | `critical-deploy-stub.yml` | Non-functional template. It must never be presented as an executable pipeline stage or counted as a runnable recovery target. |

## Canonical lifecycle

The normal full lifecycle is:

```text
flush-lifecycle
  ├─ acquire quota/lease and prepare runner capacity
  ├─ pre-flush-prep                 (Stage 1)
  ├─ quota checkpoint / pause-resume
  ├─ full-chain-flush               (Stage 2)
  │    └─ ordered workload stages
  │         └─ post-flush-prep      (verification stage 18)
  └─ release lifecycle lease and report outcome
```

The lifecycle coordinator dispatches and awaits its child stages. A standalone pre-flush-prep may hand off to flush-lifecycle with the preparation stage skipped, but the lifecycle remains the canonical coordinator. Directly dispatching full-chain-flush is an intentional lower-level/partial operation and does not, by itself, prove that the full lifecycle contract completed.

## Completion semantics

Report the following states separately:

- **Full Pipeline lifecycle:** the coordinator and all required stages selected for that run completed successfully.
- **Full Chain Flush:** the main flush workload completed successfully, including its required verification stage unless explicitly skipped.
- **Preparation-only:** pre-flush-prep completed but the lifecycle/main workload was not dispatched.
- **Partial flush:** one or more optional stages were explicitly skipped; list the skipped stages and do not label the result an unqualified full success.
- **Emergency recovery:** a critical-deploy workflow completed; report it as recovery activity, not as a Full Pipeline run.
- **Telemetry/watchdog:** supporting observations or lease repair; neither substitutes for stage completion evidence.

A green Full Chain Flush does not automatically establish that every Full Pipeline support/recovery workflow ran. Conversely, a failure in an unrelated emergency workflow or telemetry collector must not be misreported as failure of the canonical flush workload unless that workflow is explicitly made a required gate.

## Change and validation rules

1. Keep the workflow group catalog separate from the runtime dependency graph.
2. Maintain one authoritative lifecycle dependency map and keep README, architecture docs, runbooks, generated trigger docs, and workflow summaries aligned with it.
3. Any workflow added to the group must be assigned a role: lifecycle coordinator, required stage, optional stage, emergency entrypoint, recovery support, observability, or template.
4. A workflow becomes a required stage only through an explicit dependency/dispatch contract—not merely because its filename matches the group.
5. Tests should verify the normal dispatch order, lifecycle-owned lease behavior, the post-flush verification handoff, skip/partial-run reporting, and the separation of emergency/observability workflows.
6. Keep live mutations, merges, cross-platform mirror writes, and deployment actions behind their existing authorization and execution-mode gates.

## Source of truth

The workflow definitions in `.github/workflows/` implement runtime behavior. This document defines the vocabulary and intended contract; if implementation and documentation disagree, record the discrepancy and update the implementation or this contract deliberately rather than silently inferring behavior from group membership.
