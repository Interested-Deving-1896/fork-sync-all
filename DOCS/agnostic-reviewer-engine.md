# FSA Agnostic Reviewer Engine — evidence contract

## Purpose

The first implementation is a deterministic, forge-neutral evidence normalizer. It creates a review artifact bound to an exact repository, pull request, base commit, and head commit. It is intentionally an advisory evidence engine, not an autonomous approver.

## Input and output

- Input schema: `schemas/reviewer-evidence.schema.json`
- Validator/reporter: `scripts/reviewer/review-evidence.py`
- Regression tests: `tests/test_reviewer_evidence.py`
- Input contains CI/check states, test execution result, findings with severity/confidence/evidence, and governance facts.
- Output records the exact `head_sha` and `base_sha`, disposition, counts, findings, limitations, and an explicit `approval: null` / `merge_authorized: false`.

Run locally:

```sh
python3 scripts/reviewer/review-evidence.py evidence.json --output review-report.json
python3 -m unittest discover -s tests -p 'test_reviewer_evidence.py' -v
```

## Decision semantics

- `block`: a critical finding, failed check, or failed executed test exists.
- `needs_attention`: high-severity finding, pending/cancelled check, or tests not run.
- `advisory_clear`: no blocking or attention condition was present in the supplied evidence.

A skipped check is not treated as a pass; the upstream policy must decide whether that check is required. A neutral result is also preserved rather than silently promoted to success.

## Governance invariants

1. The tool does not fetch or execute pull-request code, access secrets, call provider APIs, or mutate GitHub.
2. It does not independently inspect source diffs or claim semantic review. Findings must carry evidence and provenance from a separate reviewer process.
3. It cannot submit a GitHub `APPROVE` review, request self-review, or authorize merge/deployment/release.
4. A clean automated report is not independent human approval.
5. Reports are stale when the PR head changes. Consumers must compare the report's `head_sha` with the current PR head before relying on it.
6. Human authorization and independent human review are separate governance facts.
7. The current single-maintainer identity remains author/maintainer; it must not be impersonated as an independent reviewer.

## Planned extensions

- Read-only GitHub evidence collector for PR metadata, file list/diff, check-runs, workflow provenance, and dependency/action pin audit.
- Pluggable analysis adapters with explicit model/tool identity, version, prompt/policy digest, and source references.
- Finding deduplication and confidence calibration.
- Stale-report invalidation and deterministic rerun on head SHA changes.
- Signed or otherwise tamper-evident evidence bundle.

These extensions must remain read-only and fail closed. AI-generated findings are attributed to the engine, not to a human reviewer. Any GitHub review submission or enforcement integration requires a separate governance design and authorization.

## Review intent and required actions

Evidence may include an optional, versioned `review_intent` object (currently `intent_version: 1.0.0`). Older evidence records without this object remain valid and are reported as `not_declared`; the evaluator never guesses the requested review type or action.

A declared intent records:

- **Review kinds:** code quality, security, architecture, dependencies, licensing, tests, documentation, policy compliance, provenance, performance, accessibility, compatibility, user experience, operational readiness, or another explicitly labelled kind.
- **Review mode and scope:** static analysis, semantic review, evidence audit, specialist review, human review, AI review, or a combined mode; applied to changed files, a PR/MR, branch, repository, workflow, release candidate, or operation plan.
- **Expected outputs:** findings, inline comments, a general comment, a change request, an approval recommendation, a readiness report, an evidence report, or a remediation plan.
- **Required actions:** no change, comment/inline comment, request changes, recommend or submit approval, branch/commit update, validation rerun, response to comments, discussion resolution, independent-review request, merge-readiness assessment, merge, or close.
- **Completion evidence:** explicit evidence items that must be present before the request can be considered complete.

The evaluator emits a required-action plan with an execution boundary and permitted actor for each action. This is a declarative plan only: the reviewer evidence engine performs none of the actions. Comments, review submissions, branch/commit updates, validation reruns, discussion resolution, review requests, merges, and closures require their own operation-bound authorization under FSA #1011. Approval submission is restricted to an eligible human reviewer; an AI reviewer may only make an approval recommendation. Merge additionally requires independent human approval and separate #1011 authorization.

A branch update or commit update is a requested remediation outcome, not an instruction for the review engine to write code. A merge request is a declared downstream requirement, not merge permission. A comment requirement distinguishes general PR/MR comments from inline comments through the expected-output taxonomy. Readiness remains separate from authorization and execution.

The shared intent contract is designed for reuse by the independent-review and ready-to-merge capabilities. Those engines retain their own evidence, reviewer-eligibility, policy, and authorization boundaries; this contract does not replace them or create another registry.

