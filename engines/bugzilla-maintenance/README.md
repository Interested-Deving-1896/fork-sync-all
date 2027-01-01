# Bugzilla Maintenance Engine

FSA's provider-neutral, policy-driven maintenance planner, informed by KDE's
Bugzilla maintenance bot (https://invent.kde.org/niccolove/bugzilla-bot) and
the inspectable KDE sysadmin implementation
(https://gitlab.com/openos-project/kde-ecosystem-deving/kde-groups/sysadmin/bugzilla-bot).

This first milestone is offline and proposal-only. It normalizes Bugzilla
reports, evaluates configurable signals for stale waiting-for-information
reports, unsupported product versions, crash-like titles, wishlist requests,
and duplicate pressure, then emits explainable recommendations with evidence.

It does not connect to Bugzilla, GitLab, GitHub, or KDE Invent. It does not
copy KDE's Ruby implementation, run its cron jobs, or perform any remote
mutation. The upstream project is a behavioral reference, not a runtime
dependency.

## Safety

- Disabled by default; example policy is dry-run.
- No HTTP client, credentials, scheduler, webhook listener, or write adapter.
- Every recommendation requires human review.
- Project-owned support matrices are required; do not globally infer support
  policy from KDE Plasma's lifecycle.
- Do not close, reclassify, comment on, or reprioritize reports automatically.
- Preserve issue IDs, timestamps, rule version, evidence, and reviewer
  disposition in future audit records.

## Offline use

Run planner.py with the example policy and report fixture. Run tests with
Python's standard-library unittest discovery under the tests directory.

## Planned adapters

1. Bugzilla REST read-only adapter with explicit instance allowlisting.
2. GitHub/GitLab issue and merge-request context adapters.
3. BUG:, CCBUG:, issue-URL, and commit-metadata cross-reference reconciliation.
4. Human review queue and audit log.
5. Optional mutation adapter only after separate authorization, provider
   sandbox verification, least-privilege credentials, idempotency, and rollback
   controls.
