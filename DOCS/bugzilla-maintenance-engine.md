# Bugzilla Maintenance Engine

FSA is adding a provider-neutral, offline-first maintenance planner inspired by
KDE's Bugzilla bot. The initial integration is proposal-only: it turns
normalized issue snapshots into explainable recommendations and never changes
a remote report.

The KDE implementation demonstrates useful patterns: inspect report history
and comments, batch candidate selection, avoid overwriting manual maintainer
decisions, separate test and production instances, and schedule routine
maintenance. Its NEEDSINFO flow waits 15 days before a reminder and considers
closure only after a further unanswered 15-day period following a bot-authored
reminder; very old legacy reports are excluded. Its quick modules use recent
report windows, comment-count thresholds, product exclusions, duplicate counts,
and manual-priority-history checks. It also contains write operations for comments, severity,
priority, and report status. FSA deliberately does not reproduce those
mutations in this milestone.

## Contract

- Input: normalized report ID, product, version, status, summary, status-change
  age, last-comment age and author, comment count, recent-change age, verified
  duplicate count, and human-priority-history indicator.
- Output: rule ID, recommendation, evidence, timestamp, and human-review
  disposition.
- Policy: disabled by default; dry-run; project-owned support matrix;
  remote writes disabled.
- Execution: no network, credentials, webhook, scheduler, or mutation adapter.

## Reconciliation

The offline reconciliation module scans normalized GitHub PR / GitLab MR
snapshots for explicit `BUG:` and `CCBUG:` markers and allowlisted HTTPS
Bugzilla URLs. It reports correlation candidates with provenance (title,
description, or commit message), reference text, and offsets. It does not infer
relationships from semantic similarity, fetch provider data, post comments,
apply labels, or modify Bugzilla issues. An explicit reference is not proof
that an issue is fixed.

## Integration plan

1. Offline planner and tests (implemented).
2. Read-only Bugzilla REST adapter with mocked-transport contract tests.
3. Offline explicit-reference reconciliation for GitHub PRs and GitLab MRs (implemented).
4. Provider snapshot ingestion and reviewer queue with deduplication, provenance,
   audit trail, and explicit dispositions (next).
5. Optional provider mutation adapter only after separate authorization,
   sandbox test, least-privilege credential review, and rollback plan.

KDE-specific product versions, severity rules, and lifecycle policies remain
configuration supplied by each consuming project, not global FSA defaults.
