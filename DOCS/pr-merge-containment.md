# Pull-request merge containment

## Purpose

This change makes automatic pull-request merging fail closed while the FSA
#1011 operation-scoped authorization and provider-writer revalidation contract
are not implemented at every merge-capable entrypoint. Creating reviewable
branches and pull requests remains distinct from approving, enabling
auto-merge, or merging them.

## Containment applied on this branch

| Entry point | Previous write capability | Change on this branch |
|---|---|---|
| `.github/workflows/auto-merge-prs.yml` and `scripts/auto-merge-prs.sh` | Scheduled/workflow-run automatic merge path | Already converted to manual-only, read-only no-op by this PR. |
| `.github/workflows/merge-ready-prs.yml` and `scripts/merge-ready-prs.sh` | Batch merge of green PRs using the GitHub merge REST endpoint | Workflow is now a credential-free read-only no-op; script is a credential-free no-op compatibility entrypoint. |
| `.github/workflows/pre-flush-prep.yml` and `scripts/pre-flush-prep.sh` | Pre-flush squash merge of open, clean PRs | Merge command now reports disabled and makes no merge request; workflow no longer grants `pull-requests: write`. Other prep steps remain separate capabilities. |
| `scripts/upstream-prs.sh` via `.github/workflows/upstream-prs.yml` | Opens upstream PRs and enables GitHub native auto-merge through GraphQL | PR/branch contribution flow remains, but native auto-merge is removed; created PRs remain open for review. |
| `scripts/sync-fsa-forks.sh` via `.github/workflows/sync-fsa-forks.yml` | Could directly merge a created PR when registry `auto_merge: true` | The PR remains open; the setting is reported but cannot invoke a merge API. |
| `scripts/mirror-orgs.sh` via `.github/workflows/mirror-orgs-full.yml` | Could immediately squash-merge the README-only fallback PR | The branch and PR are preserved for review; the fallback reports failure/needs-review and does not merge. |
| `scripts/pr-automation.sh` | Previously had an automatic merge path | Disabled compatibility entrypoint on this branch; no provider API calls. |

## Distinct branch-update capability

`scripts/includes/gh-api.sh::merge_upstream` and
`scripts/sync-registry-sources.sh::merge_upstream` call GitHub's
`POST /repos/{owner}/{repo}/merge-upstream` endpoint. This fast-forwards or
merges a fork branch from its upstream; it is not a pull-request merge and
does not enable native PR auto-merge. It is therefore not represented as
contained by the PR-merge changes above. It remains a separate provider branch
mutation and needs its own explicit #1011 scope before live execution.

Likewise, branch pushes, PR creation, mirror pushes, workflow dispatch,
workflow cancellation, repository creation, and settings/credential changes
are separate operations. This PR does not authorize or perform those live
operations.

## Validation requirements

- Static regression tests ensure the merge-ready workflow is read-only and
  credential-free, the pre-flush merge command is inert, and the upstream,
  fork-sync, and mirror fallback scripts contain no active PR merge or
  auto-merge writer.
- The mirror fallback test verifies that a review PR is left open and that
  default-branch alignment is not claimed as successful after the fallback.
- Shell syntax and focused Python tests must pass on the exact PR head.
- Skipped jobs are not passes. This branch must not be described as protecting
  `main` until separately reviewed and merged.
