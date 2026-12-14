# PR automation containment (temporary fail-closed state)

## Status

This branch contains a temporary quarantine of the identified PR-related and
provider-writing automation entrypoints. It is not yet installed on the default
branch and does not establish that the repository is globally safe.

Every workflow listed below has its job disabled with a single job-level
`if: false` condition. Trigger declarations are retained as event metadata;
they are not themselves a security control. The workflow jobs must remain
disabled until the relevant execution and writer boundaries have been reviewed
and accepted under the canonical FSA #1011 authorization gate.

## Quarantined entrypoints

- `.github/workflows/pr-automation.yml`: PR-event automation, including the
  former label/reviewer/comment/auto-merge script path.
- `.github/workflows/auto-merge-prs.yml`: independent scheduled,
  workflow-run, and manual merge path.
- `.github/workflows/merge-ready-prs.yml`: separate manual merge path.
- `.github/workflows/labeler.yml` and `.github/workflows/vouch-check-pr.yml`:
  `pull_request_target` paths.
- `.github/workflows/rebase-prs.yml`: branch update and conflict-comment path.
- `.github/workflows/upstream-prs.yml`: upstream PR creation path, which
  previously requested GitHub auto-merge.
- `.github/workflows/upstream-commits.yml`: upstream PR creation from direct
  mirror commits.
- `.github/workflows/cleanup-branches.yml`: branch deletion path.

## Read-only PR checks retained

- `.github/workflows/pr-gate.yml` retains its quota/health gate but no longer
  has issue or pull-request write permissions or posts comments.
- `.github/workflows/a11y-pr-gate.yml` retains its accessibility validation,
  disables checkout credential persistence, and no longer posts PR comments or
  requests write permissions.

The retained PR checks are intentionally limited to read-only credentials.

## Automatic merge decision

Automatic merging remains disabled. This branch does not authorize or enable
GitHub native auto-merge, merge queues, scheduled merges, workflow-driven
merges, or unattended merge behavior. Any future activation requires a new,
separate, operation-scoped #1011 authorization and independent review.

## Validation and limitations

`tests/test_pr_automation_containment.py` checks YAML parsing with duplicate
key rejection, job-level fail-closed conditions, the absence of misplaced
trigger-level quarantine conditions, and read-only permissions on the retained
PR checks. This is an offline structural test, not
a security proof.

The default branch still contains the original PR-event workflow and scripts
until a reviewed containment change is safely accepted there. Opening a PR
against that base is currently unsafe because the base-branch
`pull_request` workflow executes code from the PR revision with write-capable
credentials. A draft PR does not remove that exposure. Do not open the PR until
the base-branch event path has been independently contained through a safe
acceptance route.

The wider repository still requires a complete workflow/script inventory,
including reusable workflows, dispatch chains, token-bearing jobs, and
indirect writer callsites. No claim of repository-wide containment is made.
