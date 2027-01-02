# Bugzilla Maintenance Engine

FSA's provider-neutral, offline-first maintenance planner turns normalized
Bugzilla report snapshots into explainable recommendations and never changes a
remote report. KDE's implementation provides useful behavioral patterns,
including staged NEEDSINFO handling, recent-report windows, duplicate counts,
product exclusions, and protection of manual maintainer decisions. FSA does
not reproduce upstream mutation operations in this milestone.

## Contract

- Input: normalized report and project-owned support-matrix snapshots.
- Output: rule ID, recommendation, evidence, and human-review disposition.
- Policy: disabled by default; dry-run; remote writes disabled.
- Execution: no live Bugzilla calls from the planner or CI.

## Reconciliation and review

The offline reconciliation module extracts explicit `BUG:` and `CCBUG:`
markers and allowlisted HTTPS Bugzilla URLs from normalized GitHub PR and
GitLab MR title, description, and commit-message snapshots. It preserves
provenance and text offsets. It does not infer semantic relationships or
perform provider API calls.

The offline review queue deduplicates candidates by provider, repository,
change-request number, and Bugzilla ID while retaining all unique evidence.
Each item starts as pending. A reviewer disposition can be recorded as
accepted, rejected, or needs-more-evidence with a non-empty reviewer identity
and rationale. The function returns a copied item and appends an audit event;
it does not persist the queue, authenticate the reviewer, or mutate remote
systems. Acceptance is not proof that a Bugzilla issue is fixed.

## Integration plan

1. Offline planner and tests (implemented).
2. Read-only Bugzilla REST adapter with mocked-transport contract tests (implemented).
3. Explicit-reference reconciliation for GitHub PRs and GitLab MRs (implemented).
4. Offline deduplicated review queue and disposition audit contract (implemented).
5. Live provider snapshot ingestion, durable audit storage, and reviewer identity
   verification remain separate work. They require a verified environment and
   separately scoped provider authorization.
6. Optional provider mutation adapter requires separate authorization,
   sandbox qualification, least-privilege credential review, and rollback plan.

KDE-specific product versions, severity rules, and lifecycle policies remain
configuration supplied by each consuming project, not global FSA defaults.
