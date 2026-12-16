# Pull-request event intake containment

## Scope

This focused change separates untrusted ordinary `pull_request` intake from
privileged `pull_request_target` workflows.

- `pr-automation.yml` is metadata-only, read-only intake. It does not check
  out the pull-request revision, execute repository scripts, invoke third-party
  actions, read secrets, or perform provider writes.
- `vouch-check-pr.yml` and `labeler.yml` retain their event declarations for
  audit visibility but their jobs are unconditionally skipped, permissions
  are `none`, and no checkout, action, secret, or writer script is present.
- `pr-gate.yml` remains a regular `pull_request` health gate. It uses only the
  workflow-scoped token, grants `pull-requests: read` plus the narrowly needed
  `issues: write` permission for a degraded-system PR comment, and does not
  check out or execute pull-request code.
- `auto-merge-prs.yml` retains its workflow-run, schedule, and manual trigger
  declarations for audit visibility, but its job is unconditionally skipped,
  permissions are `none`, and it contains no checkout, token, merge script,
  merge command, or branch-deletion operation.

## Trust boundary

All values originating in a pull-request event payload—including PR number,
author login, head/base refs, and SHAs—are untrusted event metadata. Event
metadata is not proof of current provider state and does not authorize a later
operation. A future writer must independently fetch authoritative provider
state, bind the operation to the exact current revision and target, and obtain
the applicable operation-specific #1011 authorization before making a write.

The ordinary intake workflow is intentionally non-authorizing. It must not be
used as a source of approval, reviewer identity, merge readiness, or write
permission. The privileged `pull_request_target` workflows remain quarantined
until a separately reviewed and authorized implementation exists.

## Legacy compatibility entrypoints

`scripts/pr-automation.sh` and `scripts/vouch-check-pr.sh` are disabled
compatibility entrypoints. They do not source helpers, inspect credentials,
make API calls, change labels/comments/reviewers/PR state, or enable merging.
Fake credential-like environment values do not change that behavior.

## Validation

The focused tests assert the ordinary PR event boundary, quarantine of both
privileged PR-target workflows and the privileged auto-merge workflow, least-
privilege permissions for the PR Gate, absence
of checkout/actions/secrets/writer references, inert behavior of compatibility
entrypoints with a fake `curl` executable, and shell syntax. These tests do not substitute for authoritative
GitHub Actions schema validation, independent security review, or a safe
first-event acceptance route.
