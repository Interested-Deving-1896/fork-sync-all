# PR automation containment (temporary fail-closed state)

## Status

This branch contains a temporary quarantine of the identified PR-related and
provider-writing automation entrypoints. It is not yet installed on the default
branch and does not establish that the repository is globally safe.

Every listed workflow job is disabled with a job-level `if: false` condition.
Trigger declarations are retained as event metadata; they are not themselves a
security control. The jobs must remain disabled until the relevant execution
and writer boundaries have been independently reviewed and accepted under the
canonical FSA #1011 authorization gate.

## Quarantined workflow entrypoints

- `.github/workflows/pr-automation.yml`: PR-event automation.
- `.github/workflows/auto-merge-prs.yml`: scheduled, workflow-run, and manual
  merge path.
- `.github/workflows/merge-ready-prs.yml`: separate manual merge path.
- `.github/workflows/labeler.yml` and `.github/workflows/vouch-check-pr.yml`:
  `pull_request_target` paths.
- `.github/workflows/rebase-prs.yml`: branch update and conflict-comment path.
- `.github/workflows/upstream-prs.yml`: upstream PR creation and former
  auto-merge path.
- `.github/workflows/upstream-commits.yml`: upstream PR creation from direct
  mirror commits.
- `.github/workflows/cleanup-branches.yml`: branch deletion path.
- `.github/workflows/pre-flush-prep.yml`: former merge, cleanup, and child-dispatch
  orchestration path; the candidate now removes its credential-bearing steps.
- `.github/workflows/sync-fsa-forks.yml`: fork PR creation/auto-merge path; the
  candidate now removes its token-bearing steps and provider permissions.

## Disabled writer scripts

The following standalone writer entrypoints now terminate immediately with a nonzero exit status, before
credential checks, helper sourcing, or provider/API calls:

- `scripts/pr-automation.sh`
- `scripts/auto-merge-prs.sh`
- `scripts/merge-ready-prs.sh`
- `scripts/rebase-prs.sh`
- `scripts/vouch-check-pr.sh`
- `scripts/upstream-prs.sh`
- `scripts/upstream-commits.sh`
- `scripts/cleanup-branches.sh`
- `scripts/pre-flush-prep.sh`
- `scripts/sync-fsa-forks.sh`
- `scripts/mirror-orgs.sh`

These are deliberately inert compatibility entrypoints. This is a temporary
fail-closed measure, not an implementation of a live authorization service.
No script may resume provider writes merely because a dry-run flag is set or a
workflow is manually dispatched.

## Read-only PR checks retained

- `.github/workflows/pr-gate.yml` retains its quota/health gate without issue
  or pull-request write permissions or comment posting.
- `.github/workflows/a11y-pr-gate.yml` retains accessibility validation,
  disables checkout credential persistence, and has no comment-writing step
  or write permission.

## Automatic merge decision

Automatic merging remains disabled. This branch does not authorize or enable
GitHub native auto-merge, merge queues, scheduled merges, workflow-driven
merges, or unattended merge behavior. Any future activation requires a new,
separate, operation-scoped #1011 authorization and independent review.

## Validation and limitations

`tests/test_pr_automation_containment.py` checks duplicate-key-safe YAML
parsing, job-level fail-closed conditions, absence of misplaced trigger-level
quarantine conditions, permission-none/credential-free quarantine for the
pre-flush and fork-sync workflows, read-only permissions on retained PR checks,
and credential-free execution of every disabled writer script. The script tests
assert that each file is exactly the inert entrypoint and runs it without
credentials. The branch-push workflow runs only this offline suite.

This is structural regression evidence, not a security proof. The default
branch still contains the original workflows and writer scripts until a
reviewed containment change is safely accepted there. Opening a PR before
the base-branch PR-event path is contained can invoke unsafe base-branch
automation. Do not expose a PR event until the acceptance route is independently
confirmed safe.

The wider repository still requires a complete inventory of reusable
workflows, dispatch chains, token-bearing jobs, indirect writer callsites,
and non-shell writers. No claim of repository-wide containment is made.
