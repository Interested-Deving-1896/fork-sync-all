# Draft-State & Readiness Engine

Provider-neutral, offline-first readiness evaluator for GitHub pull requests and GitLab merge requests.

## Lifecycle states

- `KEEP_DRAFT`: the request is intentionally draft, explicitly marked draft, or lacks an author readiness declaration.
- `READY_FOR_REVIEW`: the author has declared the work ready and the configured review-entry checks pass.
- `READY_TO_MERGE`: review, approvals, exact-head CI, discussions, conflicts, acceptance criteria, and policy gates all pass. This is a recommendation only; it never merges or enables auto-merge.
- `BLOCKED`: a known hard blocker exists (stale/missing/failed head pipeline, conflicts, unresolved blocking discussions, failed security/policy gate).
- `NEEDS_HUMAN_DECISION`: evidence is missing, ambiguous, or cannot safely be interpreted.

## Input contract

A normalized request snapshot contains provider, repository, number, title, draft flag, source head SHA, target SHA, author readiness declaration, pipeline status and SHA, approval counts, conflict/discussion state, acceptance-criteria counts, security/policy gate results, and a separately supplied merge authorization flag.

The evaluator does not call provider APIs, inspect secrets, change title/draft state, request reviews, merge, or enable auto-merge. Adapters must fetch evidence and normalize it. The current source head must match the pipeline SHA exactly.

## Safety

- Offline and deterministic; no network or provider mutation.
- Missing evidence fails closed.
- A draft marker in title (`Draft:`, `WIP:`, `[Draft]`) or native draft flag keeps the request in draft.
- Passing CI alone never implies readiness.
- Ready-for-review and ready-to-merge are separate states.
- Merge authorization is not inferred from readiness. Even a `READY_TO_MERGE` result is advisory and cannot authorize a merge.
- Draft-state transitions require a separate explicit provider-side authorization and must be recorded as auditable actions.

Run tests: `python -m unittest discover -s tests -p 'test_draft_readiness*.py'`.
