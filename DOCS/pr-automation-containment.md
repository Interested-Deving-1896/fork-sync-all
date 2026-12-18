# PR automation containment (temporary fail-closed state)

## Status

This branch contains a temporary quarantine of the identified PR-related and
provider-writing automation entrypoints. It is not installed on the default
branch and does not establish that the repository is globally safe.

Every listed workflow job is disabled with a job-level `if: false` condition.
Trigger declarations are retained only where useful for audit visibility;
triggers are not security controls. Jobs remain disabled until the relevant
execution and writer boundaries are independently reviewed and accepted under
the canonical FSA #1011 authorization gate.

## Quarantined workflow entrypoints

- `.github/workflows/pr-automation.yml`: PR-event automation; no checkout,
  script execution, secrets, or provider permissions.
- `.github/workflows/auto-merge-prs.yml`: scheduled, workflow-run, and manual
  merge entrypoint; now has no executable steps, checkout, secrets, or provider
  permissions.
- `.github/workflows/merge-ready-prs.yml`: manual merge entrypoint; now has
  no executable steps, checkout, secrets, or provider permissions.
- `.github/workflows/labeler.yml` and
  `.github/workflows/vouch-check-pr.yml`: `pull_request_target` paths.
- `.github/workflows/rebase-prs.yml`: branch update and conflict-comment path.
- `.github/workflows/upstream-prs.yml`: upstream PR creation and former
  auto-merge path.
- `.github/workflows/upstream-commits.yml`: upstream PR creation from direct
  mirror commits.
- `.github/workflows/cleanup-branches.yml`: branch deletion path.
- `.github/workflows/pre-flush-prep.yml`: former merge, cleanup, and
  child-dispatch orchestration path; credential-bearing steps removed.
- `.github/workflows/sync-fsa-forks.yml`: fork PR creation/auto-merge path;
  token-bearing steps and provider permissions removed.

- `.github/workflows/ota-opt-in.yml`: manual opt-in workflow previously
  pushed configuration and opened an upstream issue.
- `.github/workflows/pin-manager.yml`: scheduled/manual version, profile,
  and issue pin updates.
- `.github/workflows/ota-release.yml`: tag/manual release publication, OTA
  delivery, PR creation, and CHANGELOG push.

The branch also quarantines additional source and consumer writers by
setting every job to `if: false` and removing workflow-level token permissions:

- `sync-uaa-vendor.yml`: scheduled/manual/push-triggered UAA vendor sync into
  the canonical repository.
- `sync-template.yml`: template propagation, repository creation, and
  injection into managed consumers.
- `ota-self-update.yml`: scheduled/manual OTA source application and PR
  creation.
- `ota-reconcile.yml`: scheduled/manual consumer reconciliation and OTA
  stamps/PRs.

The same branch also quarantines the following high-impact scheduled/manual
writer workflows by setting every job to `if: false` and removing effective
workflow/job token permissions (`permissions: {}`):

- `mirror-orgs-full.yml`, `mirror-to-osp.yml`,
  `mirror-osp-to-gitlab.yml`, and `mirror-osp-to-ooc.yml`: mirror pushes.
- `mirror-chain-dispatch.yml`: cross-platform mirror orchestration.
- `rotate-token.yml`: credential/secret rotation.
- `critical-deploy-all.yml`: multi-platform deployment/commit/dispatch.
- `full-chain-flush.yml`: full lifecycle flush and downstream writer chain.

These branch changes are containment-only. They do not perform, authorize, or
propagate any mirror, token, deployment, or flush operation.

## Disabled writer scripts

The following standalone writer entrypoints terminate immediately with a
nonzero exit status, before credential checks, helper sourcing, or provider/API
calls:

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

These are inert compatibility entrypoints, not a live authorization service.
No script may resume provider writes merely because a dry-run flag is set or a
workflow is manually dispatched.

## PR-triggered validation token boundary

`.github/workflows/validate-config.yml` retains read-only validation, but its
`fsa-check` job now checks out only
`${{ github.event.pull_request.base.sha || github.sha }}` and sets
`persist-credentials: false`. It uses the read-only `github.token` rather
than injecting `SYNC_TOKEN`. This prevents the PR-triggered detection job
from executing a modified PR copy of `scripts/includes/fsa-mode.sh` while a
repository PAT is present in its environment. Other validation jobs may still
inspect PR content, but they receive no repository PAT and retain only the
workflow's read-only token permissions.

A regression test asserts the trusted-base ref, disabled checkout credential
persistence, and absence of `secrets.SYNC_TOKEN` in this workflow.

## Read-only PR checks retained

- `.github/workflows/pr-gate.yml` retains its quota/health gate without issue
  or pull-request write permissions or comment posting.
- `.github/workflows/a11y-pr-gate.yml` retains accessibility validation,
  disables checkout credential persistence, and has no comment-writing step
  or write permission.

## Automatic merge decision

Automatic merging remains disabled. This branch does not authorize or enable
GitHub native auto-merge, merge queues, scheduled merges, workflow-driven
merges, or unattended merge behavior. Any future activation requires separate
operation-scoped #1011 authorization and independent review.

## Validation and limitations

`tests/test_pr_automation_containment.py` checks duplicate-key-safe YAML
parsing, job-level fail-closed conditions, absence of misplaced trigger-level
quarantine conditions, no latent steps/secrets/checkout in the two merge
workflows, permission-none/credential-free quarantine for pre-flush and
fork-sync workflows, read-only permissions on retained PR checks, and
credential-free execution of every disabled writer script. The script tests
assert that each file is exactly the inert entrypoint and run it without
credentials. The branch-push workflow runs only this offline suite.

This is structural regression evidence, not a security proof. The default
branch still contains the original workflows and writer scripts until a
reviewed containment change is safely accepted there. Opening a PR before the
base-branch PR-event path is contained can invoke unsafe base-branch automation.
Do not expose a PR event until the acceptance route is independently confirmed
safe.

Additional writer paths covered by the expanded branch quarantine include:

- Platform-specific critical-deploy workflows for OOC, OSP, and GitLab, plus
  the canonical critical-deploy workflow.
- Stale-repository deletion and template-pollution cleanup.
- Mirror watchdog retries and release, GHCR, Flatpak, PyPI, and RPM artifact
  publication.
- Queue management, quota reservation, and rate-limit re-dispatch.
- Flush lifecycle orchestration and repository-settings enforcement.
- GitLab variant sync, upstream mirror/source sync, fork sync, Sync-in,
  registered-import sync, and registry-backed sync.
- Vouch management/onboarding, workflow-completion dispatch routing, and
  kernel-content publication.
- Mirror-repository creation and OSP mirror setup.

For these workflows every job is disabled and workflow-level permissions are
set to `none`; job-level permission overrides are removed. This is a
temporary fail-closed state, not a permanent removal of capabilities.

The subsequent audit also identified and quarantined:
- Ona project API reconciliation.
- KDE Groups and KDE Neon mirror synchronization.
- PieroProietti GitHub and GitLab fork synchronization.
- Shell-tools vendor synchronization and Btrfs development-branch synchronization.
- Organization-reference and identity-asset reconciliation.
- Vouch-to-CODEOWNERS regeneration/PR creation.

These ten workflows are included in the expanded regression-test inventory.

The wider repository still requires a complete inventory of reusable
workflows, dispatch chains, token-bearing jobs, indirect writer callsites, and
non-shell writers. No claim of repository-wide containment is made.
