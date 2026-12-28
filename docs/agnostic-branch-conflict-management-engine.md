# Agnostic Branch Conflict Management Engine

**Status:** initial offline/read-only implementation; draft proposal  
**Related:** existing Branch Synchronization Engine (#983), PR #1746, Global Authorization Gate (#1011)

## Purpose
Provide a provider-neutral engine to detect, classify, explain, and plan the handling of Git branch conflicts across GitHub, GitLab, Gerrit, and local repositories. It complements the existing Branch Synchronization Engine; it does not create a competing branch writer.

## Contract
Inputs are complete or explicitly incomplete conflict inventories pinned to exact base, head, and merge-base SHAs. Each conflict records a repository-relative path, conflict kind, and available merge stages. Outputs are deterministic, sorted, and include a disposition and reason for every path.

The first implementation classifies content/add-add/modify-delete/mode conflicts as manual-resolution candidates only when both sides are present. Binary, submodule, directory/file, rename/rename, rename/delete, unknown, or incomplete-stage cases require manual review. This is classification, not semantic resolution: no file content is merged, no markers are edited, and no branch is changed.

## Safety
- Read-only by construction; no Git subprocess, provider client, filesystem write, network call, or credential access.
- Incomplete evidence never produces a resolution decision.
- Exact full SHAs are mandatory; duplicate paths and unsafe paths are rejected.
- No automatic content resolution, merge, rebase, cherry-pick, branch update, force push, PR/MR update, or mirror propagation.
- Any future resolver must be a separate, typed writer adapter behind #1011, re-read refs immediately before mutation, use expected-SHA leases, preserve audit evidence, and require explicit per-operation authorization.
- Human review remains mandatory for every conflict, including entries marked manual-resolution candidate.

## Integration
The engine consumes separately collected, revision-pinned conflict evidence after the Branch Synchronization Engine (#983) has classified branch ancestry and identified a manual-review case. It emits structured path classifications for human review and downstream merge-readiness consumers. It does not feed branch-topology decisions back into #983, replace its planner, or independently perform updates.

## CLI
`python3 scripts/branch_conflict_management.py --input evidence.json` emits a deterministic JSON report. It is an offline analysis tool only.

## Validation
`tests/test_branch_conflict_management.py` covers clean inventories, text and special conflict classification, incomplete evidence, missing stages, deterministic sorting, duplicate and unsafe paths, invalid SHAs/provider/operation/stages, and immutable read-only output.

## Non-goals
No Git conflict-marker parsing or edits, no merge drivers, no automatic semantic resolution, no conflict continuation/abort commands, no merge/rebase/cherry-pick execution, no PR/MR writes, and no activation of workflows or live services.
