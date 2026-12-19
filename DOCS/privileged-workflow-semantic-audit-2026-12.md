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


## Follow-up semantic review: OIDC, upstream writers, and PyPI mirror

Review date: 2026-12-19. Scope: read-only inspection of the current `main` workflow/script pairs and the pinned OpenCode action metadata/source entrypoint. This remains a targeted semantic review, not an exhaustive workflow audit or proof of exploitability.

### `.github/workflows/opencode.yml` and pinned `anomalyco/opencode/github` action

- The workflow accepts both `issue_comment` and `pull_request_review_comment` events and invokes the job when the comment body contains or starts with `/oc` or `/opencode`. The inspected workflow contains no actor allowlist, collaborator-permission gate, or explicit trusted-PR-context check.
- The job grants `id-token: write` and passes `ZHIPU_API_KEY` to the third-party action. The action at the pinned commit uses a composite action which downloads the latest OpenCode release version at runtime, installs through `https://opencode.ai/install`, then runs `opencode github run`. Thus the action repository commit is pinned, but the downloaded runtime and installer are not pinned by the workflow.
- The workflow's declared GitHub permissions are read-only for contents, pull requests, and issues, but OIDC token issuance and the model API key remain sensitive capabilities. The external OIDC exchange service's trust policy, audience/issuer constraints, token scope, and resulting GitHub App installation permissions were not observable in this repository review.
- Recommended: restrict eligible actors and event contexts before granting OIDC or exposing the model key; validate command syntax as a whole-line command; pin the runtime and verify installer/artifact integrity; document and verify the OIDC trust policy and resulting installation permissions. Do not infer an exploit or assume the OIDC trust policy is misconfigured from workflow YAML alone.

### `.github/workflows/upstream-commits.yml` and `scripts/upstream-commits.sh`

- The workflow runs on a daily schedule and after the mirror workflow completes, in addition to manual dispatch. Its scheduled/workflow-run invocations have no dry-run input; the expression passed to `DRY_RUN` therefore evaluates to false, while the script defaults to live mode when the variable is unset.
- The workflow grants `contents: write`, `pull-requests: write`, and `id-token: write`, and supplies `SYNC_TOKEN`. The inspected script uses the PAT for GitHub API calls and authenticated Git operations; no OIDC use was found in the inspected script. The OIDC permission appears unnecessary unless another dependency requires it (not established here).
- The script clones a mirror default branch and force-pushes it to a newly named upstream branch, then opens a PR. It checks for branch/PR existence first, but the force flag is unnecessary for a new branch and creates avoidable overwrite risk if a race or unexpected branch creation occurs after the check. The script currently does not enable auto-merge in the inspected implementation, despite older comments describing that behavior.
- Recommended: make scheduled/workflow-run paths fail closed in dry-run; remove unused OIDC after dependency verification; use non-force branch creation and treat an existing branch as a conflict; verify source/destination ancestry, exact SHA, branch ownership, and PR base before any write; require a separately authorized live mode.

### `.github/workflows/mirror-pypi.yml` and `scripts/mirror-pypi.sh`

- The workflow's `DRY_RUN: ${{ inputs.dry_run || 'true' }}` expression resolves to the string `true` when the boolean input is false and also resolves to true when the input is true. As written, the workflow cannot pass a false value to the script.
- The workflow supplies `UPSTREAM_OWNER`, but the script requires `UPSTREAM_REPO`, `ORG_PREFIX`, and `RELEASE_TAG` as well. The script comments explicitly describe it as intended to run in a consumer repository, not directly from this workflow.
- The inspected script rebuilds/repackages artifacts and prints that they are ready for PyPI; no actual twine upload command was present in the fetched source. The workflow grants `id-token: write`, but the script does not use OIDC trusted publishing.
- Recommended: either remove/retire the nonfunctional workflow wrapper or define and validate a complete input/contract, make dry-run semantics explicit and tested, and keep trusted publishing in the consumer repository with a verified OIDC identity. Do not describe this workflow as successfully publishing packages based on the current source.

### Evidence limits

These findings are based on the exact current `main` files fetched during this review. No workflows were dispatched, no tokens/secrets or external trust settings were inspected, no provider writes were attempted, and no changes were made to `main`, repository settings, or production publishing. Recommendations are not proof that any vulnerability has been exploited.
