# PR/MR Operator Assistance Engines

This document defines the offline-first contract boundary for FSA issues #1631 and #1632.

## 1. Ownership and composition

These capabilities are provider-neutral read-only assessment and presentation layers. They consume provider-native observations through existing adapters and link to existing specialist owners. They do not create another PR/MR lifecycle manager, branch writer, merge executor, reviewer authority, authorization gate, workflow dispatcher, registry, or evidence journal.

- #1631: Branch Update & Merge Linking classifies whether a branch update is actually required, links to an implemented update route, and reports merge readiness separately.
- #1632: Human & Manual Input audits genuine human requirements, deduplicates them, and presents safe next steps with authoritative completion evidence.
- #1542 remains the downstream guarded merge-eligibility/auto-merge workstream. Auto-merge remains disabled absent separate activation authorization.
- #1011 remains the sole authorization authority; #1168 the sole engine registry; #1175 workflow bindings; #1240 mutation execution; #1237/#1248 evidence and identity.

Both capabilities remain pending and unregistered until #1168/#1175 acceptance criteria are met.

## 2. Branch update and merge linking

### Candidate inclusion

The default actionable view includes a PR/MR only when all are true:

1. Provider observation is complete and current.
2. Exact repository/project, PR/MR identity, source/target refs, head SHA and base SHA are known.
3. Provider-native comparison plus repository policy establishes that an update is required—not merely recommended.
4. An existing update route is implemented and supports the provider and target.
5. Evidence has not expired or been invalidated by a head/base change.

Everything else remains outside the actionable list and is counted by reason: recommended, current, unsupported, unknown, stale, inaccessible, or incomplete.

### Separate readiness dimensions

Update requirement is not merge readiness. Report independent dimensions for CI/checks, reviews/approvals, CODEOWNERS, draft state, conflicts/mergeability, protection/rulesets, and evidence freshness. Unknown is never green. A branch update invalidates readiness evidence until the new exact head/base pair is re-evaluated.

### Existing implementation findings

The current `.github/workflows/rebase-prs.yml` delegates to `scripts/rebase-prs.sh`, which has write permissions and can update behind branches and post conflict comments. It is a writer, not a read-only discovery endpoint. The new engine must not call or dispatch it during audit/planning; it may link to it only as an existing route and must disclose its mutation class and required authorization.

The current `.github/workflows/merge-ready-prs.yml` delegates to `scripts/merge-ready-prs.sh`. That script is a merge writer. Its current CI helper treats no check-runs as `none`, and the caller proceeds to merge on `success|none`; it also does not independently establish review, CODEOWNERS, protection/ruleset or exact complete check coverage. Therefore this workflow is not evidence that an item is fully merge-ready. The new read-only layer must mark these readiness dimensions unknown unless authoritative evidence is supplied. Do not invoke or change this writer under this scope.

## 3. Human and manual input audit

The human-input report is a requirement register, not an approval or task-completion authority. Each requirement must have provenance, target identity, category, requiredness, responsible party only when authoritative, rationale, impact, prerequisites, safe remediation guidance, authoritative destination, freshness, and a verifiable completion condition.

Classify actions into blocking now, required before merge, required before release/deployment, recommended, waiting on external party, and unknown/unverified. Keep the complete audit accessible even when a concise next-actions view is shown. Deduplicate repeated manifestations while retaining all source references.

Human decisions, reviewer approvals, environment approvals and waivers must never be inferred, simulated, auto-submitted, or impersonated. Missing evidence is unknown, not satisfied. Credential gaps may identify an opaque reference and approved secret-management destination; secret values must never be collected or emitted.

### Conflict and timestamp handling

Observation timestamps must be ISO 8601 date-times with an explicit UTC offset; timezone-naive values are invalid and make the observation stale/unknown rather than being interpreted in the runner's local timezone.

When duplicate requirement IDs disagree on state, requiredness, owner type, or blocking phase, the merged requirement is marked unknown. Conflicting classification fields are set to unknown, the conflicting field names are exposed in `conflicting_fields`, and provenance from every observation is retained. A same-state duplicate is not considered consistent if its classification metadata conflicts. Human verification is required before the item can be treated as actionable or complete.

## 4. Shared evidence rules

- Every observation has provider, repository/project identity, PR/MR identity, source, observed-at time, and source revision or immutable SHA where applicable.
- Evidence completeness and pagination status are explicit.
- A changed head/base SHA invalidates all dependent checks and readiness.
- Stale, inaccessible, contradictory, incomplete or unsupported evidence yields unknown/blocked.
- A report is not a mutation plan authorization.
- Completion is reported only after authoritative provider read-back or accepted evidence proves the postcondition.

## 5. Security boundaries

No live provider mutation, workflow dispatch, branch update, rebase, push, merge, approval, reviewer change, settings/protection/environment change, credential access/rotation, release, deployment, mirror propagation or production activation is part of these engines' initial scope. Any future writer requires a separate operation-bound #1011 authorization at the actual writer boundary.

## 6. Validation requirements

Use deterministic offline GitHub/GitLab fixtures. Tests must prove:
- exact SHA binding and invalidation;
- update-required vs recommended vs up-to-date vs unknown distinctions;
- no actionable candidate without a real implemented route;
- separate update and merge-readiness dimensions;
- incomplete checks/reviews/pagination never become positive readiness;
- human requirements are not fabricated, auto-completed, waived or impersonated;
- deduplication preserves provenance;
- conflicting duplicate classification metadata fails closed;
- timezone-naive observation timestamps are rejected;
- secret values are redacted and never requested;
- evaluation and report generation invoke no provider writer or workflow dispatcher.

A schema-valid report or successful unit test does not establish provider coverage, operational workflow binding, or live readiness.
