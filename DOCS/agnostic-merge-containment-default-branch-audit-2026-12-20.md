# Agnostic Merge-Containment Engine — default-branch audit snapshot

## Snapshot identity

- Repository: `Interested-Deving-1896/fork-sync-all`
- Observed default branch: `main`
- Exact observed revision: `2a48dbc2b407b46a26bfd4deda4143522bc8b4ac`
- Observation date: 2026-12-20
- Collection mode: read-only GitHub source inspection
- This snapshot is not a live provider-settings audit and does not certify repository-wide containment.

## Inventory counts

The GitHub repository directory listing returned:
- 195 files under `.github/workflows/` with `.yml` or `.yaml` extensions.
- 212 entries under `scripts/`; this count includes directory entries and is not a count of executable scripts.

Counts establish the size of the initial search surface only. They do not prove complete transitive call-graph coverage.

## PR-event trust boundary

### Improved default-branch intake

At the observed revision, `.github/workflows/pr-automation.yml` is a read-only intake for `pull_request` events. Its job grants `contents: read`, does not check out the PR head or execute contributor-controlled code, and emits a bounded event summary. The workflow explicitly disclaims labels, comments, reviewer requests, and auto-merge.

This is a current-main observation. It must not be attributed to the unmerged feature branch, and it supersedes the earlier observation that this particular workflow executed PR-controlled code with write credentials.

### Remaining privileged PR-event paths

- `.github/workflows/vouch-check-pr.yml`: `pull_request_target`; `pull-requests: write` and `issues: write`; injects `SYNC_TOKEN`; invokes `scripts/vouch-check-pr.sh` with `DRY_RUN: false`. The script contains authenticated POST and PATCH calls.
- `.github/workflows/labeler.yml`: `pull_request_target`; PR/issue write permissions; passes `GITHUB_TOKEN` to the labeler action.

These are unresolved privileged event routes. Their exact trust and data-flow behavior requires full step/action/script review; this snapshot does not claim exploitation or prove that untrusted code reaches the writer.

## Other privileged route classes observed

| Route class | Default-branch evidence | Classification note |
|---|---|---|
| PR merge / native auto-merge | `auto-merge-prs.yml`, `scripts/auto-merge-prs.sh`; `merge-ready-prs.yml`, `scripts/merge-ready-prs.sh` | Separate scheduled, workflow-run, or manual merge writers; both workflows declare write permissions. |
| PR branch update / rebase | `rebase-prs.yml`, `scripts/rebase-prs.sh` | Scheduled/workflow-run/manual path; write permissions and `SYNC_TOKEN`; includes update-branch API and a force-with-lease rebase push path. |
| Fork branch advancement | `scripts/sync-pieroproietti-forks.sh`, `scripts/sync-registry-sources.sh` | GitHub `POST /merge-upstream`; the former also contains a branch-ref PATCH path. Not a PR merge. |
| Cross-platform mirror push | `git-platform-sync.yml`, `scripts/git-platform-sync.sh`, `mirror-osp-to-gitlab.yml` | Git push and GitLab-token-backed mirror paths; not PR merges. |
| Release/tag movement | `mirror-releases.yml`, `scripts/mirror-releases.sh`, `upload-asset.yml`, `scripts/upload-asset.sh` | Release creation/asset upload and commit-push paths; not PR merges. |
| Dispatch orchestration | `workflow-completion-router.yml` | Scheduled/manual router includes explicit downstream `workflow_dispatch` calls. Dispatch is an orchestration route, not itself a merge. |

The table is a set of confirmed discovery leads, not an exhaustive inventory of all callers or all writers. Further route discovery must inspect every reachable reusable workflow, composite action, script/function, API adapter, and external provider-native control.

## Branch relationship and validation boundary

At the time of this snapshot:
- `main`: `2a48dbc2b407b46a26bfd4deda4143522bc8b4ac`
- `feat/agnostic-merge-containment-offline`: `a58c1651ede9ffa922c66d8452fbc10404128973`
- Merge base: `3d048707aa8a663e244201564f51e31a7d610344`
- Compare: 48 commits ahead / 1 behind; 15 new files, no existing files modified.

The one-commit divergence means the previously validated feature head is not a validation of the current default branch. No rebase or merge is performed by this snapshot.

## Assurance disposition

Repository-wide assurance remains **partial / unknown**. In particular, no complete transitive workflow/script/API call graph, GitHub/GitLab native setting observation, merge-queue/ruleset verification, or independent security review is represented here.

Automatic merging remains disabled as the governing policy. The repository's previously observed `allow_auto_merge=true` capability remains an unresolved provider configuration fact; this work has not changed it.

## Explicit non-actions

No PR was created; no workflow was manually dispatched or rerun; no provider mutation, branch/ref update, rebase, force-push, merge, approval, credential/secret/token change, repository setting/ruleset change, runner/schedule change, registration, binding, activation, release, deployment, or mirror write was performed.

This snapshot is evidence for continued read-only assessment only. It does not grant authorization and does not establish containment.
