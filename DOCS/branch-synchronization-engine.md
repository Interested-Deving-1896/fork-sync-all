# Branch Synchronization Engine

## Purpose

The provider-neutral Branch Synchronization Engine (#983) plans safe refreshes of open PR branches against their declared base branches. It consumes exact, revision-pinned snapshots and emits a deterministic parent-first plan. It is distinct from:

- Branch Topology (#903/#902), which discovers relationships and graph structure;
- Update PR Branches (#876), which is the existing GitHub-specific refresh workflow;
- Stacked PR chainloader (#930), which performs opt-in parent-first workflow updates;
- PR merge orchestration, upstream/import synchronization, and mirror publication.

The initial engine foundation is intentionally read-only. It does not invoke provider APIs, update refs, dispatch workflows, comment on PRs, merge PRs, rebase, force-push, or propagate mirrors.

## Related reconstruction path

For stale or divergent work where refreshing the existing PR branch is unsafe, use the [Agnostic Fresh-Branch Reconstruction Engine](agnostic-fresh-branch-reconstruction-engine.md). Branch Synchronization classifies and plans updates to an existing PR branch; AFBRE preserves the original source branch and plans a separate candidate rooted at a newly pinned authoritative base. The two engines are complementary and must not be conflated.

## Input contract

The CLI accepts a JSON snapshot with `schema_version: 1`, repository identity, completeness evidence, and a `pull_requests` array. The input contract is published in `schemas/branch-sync-snapshot.schema.json`. Each PR record must include:

- positive unique PR number and open/draft state;
- base/head repository identity, branch ref, and exact SHA;
- explicit ref-existence booleans;
- `comparison_consistent: true`, proving comparison results match the requested SHAs;
- non-negative `base_ahead_by` and `head_ahead_by` counts from a pinned comparison;
- explicit protection evidence (`protected: false` is required for a refresh plan);
- provider mergeability evidence (`clean` or conflict-free `behind` only).

An omitted or unknown value is not treated as safe. Incomplete inventory blocks every proposed refresh.

## Classification

| Evidence | Classification | Plan |
|---|---|---|
| Both ahead counts are zero | identical | no-op |
| Base ahead > 0, head ahead = 0 | head behind base | merge-update candidate |
| Base ahead = 0, head ahead > 0 | base behind head | no-op; do not discard head commits |
| Both ahead counts > 0 | diverged | manual review; no automatic write |
| Missing/inconsistent comparison or unknown ancestry | unknown | blocked |

Only same-repository, open, non-draft PRs with positively verified refs, exact SHAs, clean mergeability, and complete evidence can receive a planned refresh. Fork-owned heads, protected heads, stale stack edges, ambiguous parent branches, cycles, and unresolved provider state are blocked.

Stack dependencies are inferred only when a child's base repository/ref uniquely matches another open PR's head repository/ref. The child's base SHA must equal the parent's observed head SHA. Processing order is parent-first. A child is blocked if its parent is not safely refreshable.

## CLI

```sh
python3 scripts/branch_sync_engine.py --input snapshot.json --format json
python3 scripts/branch_sync_engine.py --input snapshot.json --format markdown
```

The output contains exact expected base/head SHAs and an explicit `execution: not_authorized_read_only_plan` marker for each plan. Output is deterministic for the same snapshot.

## Existing refresh path: observed limitations

The existing `.github/workflows/rebase-prs.yml` runs on completion of the single named `Validate Config` workflow and on a two-day schedule; it does not subscribe directly to every relevant PR head/base event. Therefore a missed/absent Validate Config run can leave an open PR branch waiting for the scheduled reconciliation.

The existing `scripts/rebase-prs.sh` also needs consolidation with this engine before broad use:

- PR inventory pagination currently breaks on a failed page and can proceed with the partial file rather than failing the entire run closed.
- The merge-update API's HTTP 202/200 response is counted as updated before an independent read verifies the resulting head SHA and ancestry.
- Rebase delegates to `gh pr update-branch --rebase` without an expected-head compare-and-swap precondition in this script.
- Existing draft, conflict, blocked, unknown and quota handling is useful behavior to preserve, but it should consume the normalized planner's evidence and result states.

These are static source observations. They do not establish which workflow events actually ran or which current open PR branches are stale.

## Safety and rollout boundary

This implementation has no writer adapter. The next implementation stage may add a GitHub adapter only after its contract includes explicit target allowlists, a fresh pre-write head/base read, expected-head SHA protection, authorization revalidation at the writer boundary, post-write read-back, exact new-head check evidence, idempotency, and safe partial-failure reporting.

No live branch refresh, workflow activation/dispatch, schedule change, bulk PR update, force-push, rebase, PR merge, or mirror propagation is authorized by this PR. The separate authorization recorded on #1011 permits merging this engine's implementation PR after exact-head checks and review gates; it does not permit running the engine against other PR branches.
