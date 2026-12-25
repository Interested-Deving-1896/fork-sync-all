# Pull-request event and automatic-merge containment

## Scope

This change removes the unsafe privileged PR-automation path and disables
automatic/batch pull-request merging at the identified direct writer
entrypoints in the canonical FSA repository. PR event intake records only
untrusted event metadata with read-only permissions; it does not execute
PR-controlled code, authenticate provider state, or authorize later writes.

Opening reviewable PRs and pushing their contribution branches remain
separate capabilities. Neither implies approval, auto-merge enablement,
merge-queue admission, or PR merge execution.

## Contained entrypoints

| Entry point | Containment |
|---|---|
| `.github/workflows/pr-automation.yml` / `scripts/pr-automation.sh` | The pull-request workflow is read-only metadata intake with no checkout, script execution, or secrets. The legacy privileged script is a credential-free no-op. |
| `.github/workflows/auto-merge-prs.yml` / `scripts/auto-merge-prs.sh` | Manual-only, read-only placeholder; the script exits without credentials or provider calls. |
| `.github/workflows/merge-ready-prs.yml` / `scripts/merge-ready-prs.sh` | Manual-only, read-only placeholder; the script exits without credentials or provider calls. |
| `.github/workflows/pre-flush-prep.yml` / `scripts/pre-flush-prep.sh` | The merge-ready step is a no-op; the workflow grants only `pull-requests: read`. Other prep capabilities are unchanged and separately gated. |
| `.github/workflows/vouch-check-pr.yml` | Converted from privileged `pull_request_target` execution to read-only `pull_request` metadata intake. No checkout, secret, script execution, comment, label, or close operation occurs. Vouch enforcement is deferred until a separately reviewed writer revalidates authoritative state and obtains a fresh #1011 decision. |
| `.github/workflows/labeler.yml` | The privileged `pull_request_target` label writer is disabled and replaced with a read-only placeholder. Labels are not written by this workflow. |
| `scripts/upstream-prs.sh` | Upstream PRs may still be created after the existing branch-contribution path; GraphQL native auto-merge is removed and PRs remain open for review. |
| `scripts/sync-fsa-forks.sh` | Legacy `auto_merge: true` configuration is reported but cannot trigger a PR merge. |
| `scripts/mirror-orgs.sh` | README fallback PRs remain open for review; the script does not claim default-branch alignment after an unmerged fallback. |

## Trust boundary and separate capabilities

The PR event payload is untrusted metadata, not authenticated current provider
state and not an authorization decision. Any future writer must independently
re-fetch authoritative provider state and obtain an operation-bound FSA #1011
decision immediately before its write.

The GitHub `POST /merge-upstream` operation updates a fork branch and is not a
PR merge. It remains a distinct provider branch mutation. Branch pushes, PR
creation, workflow dispatch/cancellation, repository creation, mirror writes,
credential/settings changes, releases, and deployments are also distinct
operations and are not authorized by this change.

This document does not claim that `main` is protected. It does not authorize
merging this PR, enabling auto-merge, requesting a merge queue, or executing
any protected live workflow.

## Validation

The structural regression tests parse workflow YAML, check trigger and
permission structure, inspect the pre-flush merge step, verify removal of
known direct PR merge/auto-merge calls, assert that the Vouch and labeler
workflows are unprivileged read-only placeholders, execute disabled
compatibility scripts without credentials, and run Bash syntax checks.
Skipped CI jobs are not passes. Exact-head CI and independent review remain
required.
