# Branch Synchronization ↔ Conflict Management Integration

**Status:** offline integration contract; no writer or workflow binding
**Owners:** Branch Synchronization Engine (#983) and Agnostic Branch Conflict Management Engine (PR #1746)
**Authorization:** Global Authorization Gate (#1011) remains authoritative.

## Responsibility boundary

The Branch Synchronization Engine is the sole branch-topology and refresh-planning authority. It classifies exact-SHA branch relationships and emits a read-only plan. A diverged relationship is reported as `conflict_review` / `manual_review`; it is never converted into a refresh operation.

The Agnostic Branch Conflict Management Engine is a downstream evidence classifier. It consumes a separately collected, complete or explicitly incomplete conflict inventory pinned to the same base and head SHAs plus a merge-base SHA. It classifies paths and review dispositions only. It does not compute branch ancestry, decide whether a branch should be refreshed, or write a resolution.

## Handoff contract

1. Obtain a complete Branch Synchronization snapshot with exact repository/ref/base/head identities and consistent comparison evidence.
2. If the planner reports `conflict_review`, preserve its expected base/head SHAs and do not refresh the branch.
3. Obtain conflict-stage evidence from a separately authorized, read-only provider/local collector. The collector must identify the same repository, refs, base SHA, head SHA, and exact merge-base SHA. The conflict manager does not fetch or synthesize this evidence.
4. Run the conflict manager against that evidence. Incomplete, stale, mismatched, ambiguous, or missing-stage evidence remains blocked/manual review.
5. Present the two reports together as review evidence. A `manual_resolution_candidate` is not a resolution and does not authorize any mutation.
6. After a human-reviewed resolution, any branch update, merge, rebase, cherry-pick, or PR/MR change must go through its existing typed writer owner and #1011 with fresh expected-SHA checks and separate explicit authorization.

## Fail-closed invariants

- A clean/no-conflict conflict inventory cannot override a blocked or incomplete Branch Synchronization plan.
- A Branch Synchronization `conflict_review` state cannot be downgraded by the conflict manager.
- The conflict manager's base/head SHAs must exactly match the planner's pinned SHAs; its merge-base SHA must be a full SHA and independently evidenced.
- Missing conflict inventory is unknown, not conflict-free.
- No engine may infer conflict details from ahead/behind counts alone.
- No automatic conflict resolution, branch update, PR/MR update, merge, rebase, cherry-pick, force push, prune, delete, or mirror propagation is part of this integration.

## Current implementation status

The offline integration layer is implemented by `scripts/branch_conflict_sync_integration.py`. It accepts only a diverged/manual-review branch plan and a complete conflict report whose repository, refs, base SHA, and head SHA exactly match. It emits `human_review_ready` only for a revision-matched report with actual conflicts; mismatches, incomplete evidence, empty inventories, malformed inputs, and non-conflict sync plans are blocked. The fixture tests both planners and the handoff validator using synthetic evidence. It is not a provider adapter, registry registration, workflow binding, or live acceptance test. Canonical registration remains with #1168 and operational workflow bindings with #1175.
