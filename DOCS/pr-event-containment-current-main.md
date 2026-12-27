# PR-event and merge-writer containment

## Scope

This change applies a narrow, fail-closed containment boundary to four default-branch workflows:

- `.github/workflows/auto-merge-prs.yml`: the scheduled/workflow-run/manual automatic merge executor is disabled.
- `.github/workflows/merge-ready-prs.yml`: the manual merge-ready executor is disabled.
- `.github/workflows/vouch-check-pr.yml`: changed to unprivileged `pull_request` intake with read-only permissions; it does not check out PR code or perform trust decisions or writes.
- `.github/workflows/labeler.yml`: the privileged label writer is disabled.

## Security properties

- No `pull_request_target` trigger remains in the Vouch intake.
- No checkout or PR-head code execution occurs in the Vouch intake.
- No `SYNC_TOKEN`, `GITHUB_TOKEN` secret, or other secret is passed to these workflows.
- No comments, labels, PR closure, branch updates, approvals, or merges are performed.
- Merge executor workflows are guarded by a constant-false job condition and have read-only permissions.
- Legacy scripts are retained for audit/history; this change does not claim they are safe to invoke independently.

## Deliberate limitations

Vouch enforcement, automatic labeling, and automated merging are unavailable after this containment. A read-only intake check is not an access-control gate and does not replace human trust, security, or independent-review decisions. Required branch protections and repository settings must be audited separately; this PR does not change settings.

Re-enablement requires a separate governance design, exact-head CI, eligible independent human review, and operation-bound authorization under FSA #1011. This PR is not authorization to merge, dispatch a privileged workflow, modify secrets/settings, propagate mirrors, or activate production automation.
