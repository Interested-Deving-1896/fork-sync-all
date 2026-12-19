# Privileged workflow semantic audit — December 2026

## Status and scope

This document records a targeted, read-only semantic review of selected workflow/script pairs on the default branch. It is an audit artifact, not an authorization to activate, dispatch, merge, publish, deploy, or otherwise execute any writer.

The review covered:

- `.github/workflows/opencode.yml`
- `.github/workflows/upstream-commits.yml` and `scripts/upstream-commits.sh`
- `.github/workflows/mirror-pypi.yml` and `scripts/mirror-pypi.sh`
- `.github/workflows/vouch-manage.yml`
- `.github/workflows/pr-gate.yml`
- `.github/workflows/pr-lifecycle-guard.yml`
- `.github/workflows/merge-ready-prs.yml` and `scripts/merge-ready-prs.sh`

No workflow was dispatched. No provider write, merge, approval, release, deployment, mirror propagation, token rotation, or settings change was performed. No external OIDC provider or PyPI trusted-publisher configuration was inspected. Third-party action runtime behavior was not independently verified.

## Findings

### 1. Comment-triggered OpenCode agent and OIDC trust boundary

The workflow listens to both `issue_comment` and `pull_request_review_comment`. Its command predicate accepts `/oc` or `/opencode` anywhere in a comment body. The inspected workflow contains no commenter allowlist or permission check. It grants `id-token: write` and passes `ZHIPU_API_KEY` to a pinned third-party action.

The action is pinned to a commit, which improves supply-chain reproducibility, but does not establish that its behavior is safe for untrusted comment or PR data. The external OIDC trust policy was not available for inspection.

**Recommended disposition:** treat comment text as untrusted input, add an explicit trusted-actor and PR-context policy, and verify issuer, audience, repository, ref, environment, and actor restrictions in the external OIDC trust configuration. Do not assume exploitability or change provider-side OIDC policy without evidence.

### 2. Vouch management event/context mismatch

The workflow advertises `workflow_dispatch` inputs, but its only job is guarded by expressions against `github.event.comment.body`. A manual dispatch has no comment body, so the advertised manual path cannot reach the job.

The `issue_comment` trigger also runs for PR conversation comments. The workflow does not explicitly distinguish issue comments from PR comments or constrain command scope. It does perform a collaborator permission lookup and only proceeds for admin, maintain, or write permission; retain this authorization gate.

Commands are extracted by searching the entire comment body rather than requiring a single anchored command line.

**Recommended disposition:** separate or normalize manual and comment-triggered entry paths; define issue-versus-PR command policy; parse one anchored command line; and test unauthorized users, issue comments, PR comments, malformed/multiline input, and dispatch inputs. Preserve authorization before every write.

### 3. PR Gate permission minimization

The inspected PR Gate steps use `issues: write` to post a degraded-system comment. They do not use the granted `pull-requests: write` permission.

**Recommended disposition:** reduce `pull-requests` to read or none, keeping only the minimum issue-comment permission. The branch-only containment implementation already demonstrates the narrower permission shape; default-branch activation remains separately gated.

### 4. Manual merge-ready workflow is too broad

The workflow grants `contents: write` and `pull-requests: write`. The script merges PRs when check-runs are successful **or absent** (`none`). The inspected script does not verify required status checks, review approvals, draft state, mergeability, base branch, or an explicit allowlist of PRs.

The workflow expression `inputs.dry_run || 'true'` appears to turn an explicit boolean false into the fallback string `true`, so the advertised live mode may be unreachable through this workflow. The standalone script itself defaults to live mode if invoked without `DRY_RUN=true`.

**Recommended disposition:** keep this writer disabled or report-only until it requires a non-empty successful required-check set, excludes drafts, verifies approvals/mergeability/base, and uses a narrowly scoped repository/PR allowlist. Never treat missing check-runs as a green result.

### 5. Upstream direct-commit writer

The workflow grants `contents: write`, `pull-requests: write`, and `id-token: write`. The inspected script uses a PAT for API calls and git pushes; no OIDC use was identified in that script.

The script pushes the mirror's entire default-branch HEAD to a newly named upstream branch with `git push --force`, then opens a PR. A preflight branch-exists check does not eliminate a race between check and push. The workflow's manual input defaults to `dry_run: false`, so scheduled and workflow-run executions are live by default.

**Recommended disposition:** verify whether OIDC is required and remove unused authority; replace force-push with create-only semantics; verify source SHA, ancestry, branch ownership, and PR policy; and require an explicit default-deny dry-run gate before any live provider write.

### 6. PyPI mirror workflow/script contract mismatch

The workflow passes `UPSTREAM_OWNER`, `DRY_RUN`, and `REPO_FILTER`; the script requires `UPSTREAM_OWNER`, `UPSTREAM_REPO`, `ORG_PREFIX`, and `RELEASE_TAG`. The script header says it is intended to run in a consumer repository, not directly from this workflow.

The workflow grants `id-token: write`, but the inspected script builds/repackages artifacts and ends with a readiness message; no PyPI upload command was present in the inspected script.

**Recommended disposition:** clarify the publication boundary and remove misleading/unused workflow wiring or implement a separately reviewed, dry-run-first interface. Verify the PyPI trusted-publisher configuration before any publication workflow is considered safe.

### 7. PR Lifecycle Guard authority

The reusable workflow grants `actions: write` to every caller, although queue cancellation is conditional on `clear_queue=true`. The documented caller example inherits secrets, and the workflow uses `SYNC_TOKEN` for quota and queue operations.

**Recommended disposition:** split read-only quota preflight from queue mutation, so callers that only need quota do not inherit Actions write authority. Review each caller's actual need for inherited secrets and the PAT.

## Verification limitations

- This is a targeted source review, not a semantic audit of every workflow in the repository.
- No external OIDC provider trust policy, PyPI publisher configuration, token scopes, or third-party action runtime was inspected.
- No finding above asserts a demonstrated exploit.
- The default branch remains subject to the separately documented privileged PR-event bootstrap risk and Global Authorization Gate in issue #1011.

## Safe next steps

1. Independently review the findings and confirm current workflow state.
2. Implement narrow fixes on dedicated branches with structural tests and offline validation.
3. Keep all live provider writers, merges, dispatches, credential changes, releases, deployments, and mirror propagation separately gated.
4. Do not open a PR until the privileged PR-event bootstrap path has been safely contained and verified.
