# PR-event and merge automation safety containment

## Status

The privileged PR-event and autonomous merge entry points are deliberately contained in a read-only state pending full #1011 enforcement and independent acceptance. This is a safety remediation, not a replacement implementation of reviewer, labeler, vouch, or merge functionality.

## Changed entry points


- `.github/workflows/pr-automation.yml`: retains a `pull_request` informational run only. It no longer requests PR/issue write permissions, checks out code, invokes the mutating script, reads `SYNC_TOKEN`, requests reviewers, labels/comments, or enables auto-merge.
- `.github/workflows/vouch-check-pr.yml`: removes the privileged `pull_request_target` path and `SYNC_TOKEN`. It no longer invokes the script that can comment, label, or close a PR.
- `.github/workflows/labeler.yml`: removes the `pull_request_target` writer action and its write token.
- `.github/workflows/pr-gate.yml`: retains the quota-health status check but removes `issues:write`, `pull-requests:write`, and the degraded-system comment API writer.
- `.github/workflows/a11y-pr-gate.yml`: retains local accessibility linting with `contents:read`, removes PR/check write permissions and the comment-writing action.
- `.github/workflows/opencode.yml`: disables issue/review-comment-triggered AI execution, removes the model API secret and OIDC write permission pending prompt-injection review.
- `.github/workflows/auto-merge-prs.yml`: removes scheduled and `workflow_run` autonomous merge triggers. Manual invocation is a no-op report with read-only permissions.
- `.github/workflows/merge-ready-prs.yml`: manual invocation is a no-op report with read-only permissions; cross-repository merge execution and credential use are removed.
- `.github/workflows/vouch-manage.yml`: disables the comment-triggered maintainer vouch writer; the manual entrypoint is a read-only deferral until the canonical #1011 writer contract is integrated.

All nine workflows have explicit `contents: read` permissions. None retain GitHub write permissions, secret references, or write-capable API calls. The accessibility gate checks out the PR snapshot with credential persistence disabled and runs only inline lint commands; it does not execute repository scripts. The other eight workflows do not check out repository content. The PR-event workflows do not use `pull_request_target`.

## Why functionality is deferred

The former bootstrap path combined untrusted PR events with write permissions and/or `SYNC_TOKEN`; the vouch script could close PRs and write comments/labels, the PR automation script could request reviewers and enable auto-merge, the PR gate could post comments, and the merge workflows could merge and delete branches. Merely setting a dry-run input or marking a PR as draft is not an adequate boundary.

This containment intentionally disables those features rather than preserving a partially safe writer. A future implementation must route every mutation through the canonical #1011 authorization decision and writer-boundary checks, bind authorization to immutable repository/PR/head/base/check evidence, reject stale or incomplete evidence, and require applicable human approvals and branch protections. No workflow may self-authorize.

## Remaining audit surface

This is not yet a complete repository-wide merge-writer audit. The following paths remain outside this containment change and require separate call-graph review against #1011: `sync-fsa-forks.yml` / `sync-fsa-forks.sh` (downstream fork PR creation and optional auto-merge); `upstream-prs.yml` / `upstream-prs.sh` and `upstream-commits.yml` / `upstream-commits.sh` (mirror-to-canonical branch pushes, PR creation, and auto-merge); `rebase-prs.yml` / `rebase-prs.sh` (PR branch updates and conflict comments); and `pre-flush-prep.yml` / `pre-flush-prep.sh` (manual flush preparation that can merge ready PRs, cancel runs, clean branches, and hand off to the flush lifecycle). The GitLab `.gitlab-ci.yml` also schedules `upstream-prs` and other maintenance jobs, so parity and cross-platform writer paths need review rather than assuming GitHub workflow containment covers them. These paths can create/update/merge PRs or affect downstream repositories; downstream mirror/propagation mutations remain deferred. The `opencode.yml` comment-triggered AI workflow is disabled pending a separate prompt-injection and external-secret review. The separate `vouch-manage.yml` comment-triggered maintainer writer is also deferred; this avoids treating a workflow-local collaborator permission check as a substitute for the canonical #1011 writer-boundary decision.

## Validation

`tests/test_pr_event_safety_boundary.py` provides deterministic standard-library regression checks for the nine workflow definitions. `tests/test_auto_merge_protection_detection.py` now asserts that the autonomous auto-merge workflow remains disabled while retaining unit coverage of the script's protection detector. `.github/workflows/pr-event-containment-offline-tests.yml` adds a branch-scoped `push` validation job that runs the standard-library boundary suite and `bash -n` against the auto-merge script; it uses `contents: read`, a pinned checkout action, and disables persisted checkout credentials. The workflow has been committed, but no run has yet appeared for its exact head, so execution is pending and no test pass is claimed. The pytest-style auto-merge detector tests are not included in this workflow. YAML parsing, actionlint, repository ruleset verification, and end-to-end PR-event simulation remain unverified.

## Explicitly not done

No live workflow was dispatched; no credentials or secret values were accessed; no labels, comments, reviewer requests, PR state, merges, branch deletions, repository settings, protections, default-branch files, releases, deployments, or mirrors were changed. This branch is not merged and no PR is opened until the base-branch bootstrap is independently safe.


## Trusted-base validation detection boundary

The PR-triggered `.github/workflows/validate-config.yml` detection job must not execute a helper from the contributor-controlled PR revision while a repository PAT is available. It now checks out `${{ github.event.pull_request.base.sha || github.sha }}`, disables persisted checkout credentials, and passes only the read-only `github.token`. The offline boundary suite asserts all three properties and rejects any `secrets.SYNC_TOKEN` reference in this workflow. This does not make the broader default-branch PR-event path safe by itself; the other privileged handlers and merge writers remain separate acceptance blockers.
