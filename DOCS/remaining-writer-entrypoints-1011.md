# Remaining Writer Entrypoints — #1011 Fail-Closed Remediation

## Scope
This branch adds an explicit default-deny gate to the identified GitHub writer scripts:
- sync-fsa-forks.sh
- upstream-prs.sh
- upstream-commits.sh
- rebase-prs.sh
- pre-flush-prep.sh
- critical-deploy-github.sh
- critical-deploy-gitlab.sh
- critical-deploy.sh
- import-repo.sh
- mirror-orgs.sh
- mirror-osp-to-gitlab.sh
- org-storage-maintenance.sh
- provision-maintenance.sh
- rebase-lts.sh
- resolve-failures.sh
- setup-osp-mirrors.sh
- reconcile-org-refs.sh
- sync-all-forks.sh
- add-mirror-repo.sh
- mirror-to-osp.sh
- sync-forks.sh
- sync-from-gitlab.sh
- sync-pieroproietti-forks.sh
- sync-pieroproietti-gl-forks.sh
- init-kde-groups-mirror.py
- sync-kde-groups-mirrors.sh
- sync-kde-neon-mirrors.sh
- sync-eggs-docs-to-book.sh
- cleanup-branches.sh
- mirror-artifacts.sh
- sync-upstream-mirrors.sh
- rerun-after-rate-limit.sh

The canonical GitLab fork-sync-all project receives the same gate in:
- sync-forks.sh
- upstream-prs.sh
- upstream-commits.sh
- init-kde-groups-mirror.py
- sync-kde-groups-mirrors.sh
- sync-kde-neon-mirrors.sh
- critical-deploy-gitlab.sh
- provision-maintenance.sh
- org-storage-maintenance.sh
- sync-eggs-docs-to-book.sh
- cleanup-branches.sh
- mirror-artifacts.sh
- mirror-to-osp.sh
- add-mirror-repo.sh
- setup-osp-mirrors.sh
- reconcile-org-refs.sh
- rebase-lts.sh
- sync-pieroproietti-forks.sh
- resolve-failures.sh
- sync-upstream-mirrors.sh
- sync-pieroproietti-gl-forks.sh
- rerun-after-rate-limit.sh
- sync-from-gitlab.sh

Each script checks `FSA_WRITER_AUTOMATION_ENABLED` before credential validation, network calls, or mutation logic. Selected GitHub writer workflows also have job-level `vars.FSA_WRITER_AUTOMATION_ENABLED == 'true'` conditions; the GitLab CI writer jobs have matching `rules:if` conditions, so their runners are not started while the flag is absent. Missing, empty, false, or any value other than the exact string `true` exits successfully with a blocked diagnostic and performs no writes. This is a containment switch, not authorization to enable automation.

## Governance
The variable is intentionally not set by these changes. Workflow source definitions were changed only on this dedicated feature branch. No live workflow was activated or dispatched; no schedule, CI/CD variable, project setting, credential, token, mirror, PR, default branch, or production state was changed. No writer was executed. No live provider mutation was performed.

Enabling this variable later is not authorized by this change and must be separately reviewed under #1011, including per-writer scope, protected-variable handling, PR-event safety, required checks, and approval/merge policy.

## Verification
The accompanying tests are static offline regression tests. They assert the gate exists and precedes credential validation. They do not execute writer scripts, make network requests, validate GitHub/GitLab protection settings, or prove hosted CI behavior. Run the repository test suite and shell/YAML linters in a controlled offline environment before proposing activation.


## Additional scheduled and dispatch writer entrypoints

The same default-deny gate now also covers these additional GitHub writer scripts:
- pin-version.sh
- pin-profile.sh
- pin-issues.sh
- resolve-ci.sh
- create-readmes.sh

Their workflow entrypoints are gated at job level so absent or non-exact authorization does not start writer jobs:
- pin-manager.yml
- resolve-ci.yml (matrix and resolve jobs)
- create-readmes.yml
- token-health.yml (issue reconciliation job)
- notify-poller.yml (workflow-dispatch writer)
- workflow-completion-router.yml (workflow dispatch and cursor-variable writer)

The read-only token-health inspection logic remains in the workflow definition but its issue-creation/update/close job is held behind the same explicit gate. The vouch contributor-onboarding workflow is intentionally not included: it is a separate issue/schedule-driven onboarding writer and requires its own explicit #1011 addendum before containment changes are made.

## Additional generated-documentation and vendor writer containment

A further audit of hosted workflow failures found two direct-to-main documentation writers:
- `.github/workflows/update-book-index.yml`
- `.github/workflows/update-workflow-triggers-doc.yml`

The shared `scripts/push-with-rebase-retry.sh` helper is also used by the following writer workflows, so all callers are held behind the same gate:
- `.github/workflows/eco-audit.yml`
- `.github/workflows/sync-uaa-vendor.yml`

These four jobs require the exact repository variable `FSA_WRITER_AUTOMATION_ENABLED == 'true'` before a runner starts. Their workflow-level permission is read-only; `contents: write` is scoped to the gated job. The documentation workflows additionally guard their commit step. The shared push helper independently defaults to deny before fetch/rebase/push, preventing a direct invocation from bypassing the workflow boundary.

This branch does not set the variable or execute these workflows. It does not alter branch protection or required checks. The prior failed documentation pushes were rejected by GitHub repository rules because two required status checks were still expected; those failures are not treated as authorization to bypass the rules.

A branch-only validation workflow, `.github/workflows/writer-containment-offline-tests.yml`, runs on pushes to this feature branch. It has read-only repository permissions, checks out with persisted credentials disabled, installs test-only dependencies, runs the offline writer inventory and push-helper regression tests, checks the helper's shell syntax, and parses the four affected writer workflows. It does not dispatch or activate any production writer workflow and does not receive provider credentials.
