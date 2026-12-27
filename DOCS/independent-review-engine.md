# Agnostic Independent Review Engine

## Purpose

The **Agnostic Independent Review Engine** is a provider-neutral, evidence-first FSA engine for determining whether a proposed change has received genuinely independent, sufficiently evidenced review. It produces a reproducible review-evidence packet and bounded disposition; it must not manufacture approvals or replace the source forge's review system.

The engine is intended to apply across GitHub pull requests, GitLab merge requests, and future supported providers through typed provider adapters. The canonical engine registry remains #1168, and workflow ownership/bindings remain governed by #1175. This proposal is pending and is not an operational reviewer, approval service, or merge gate.

## Core invariants

1. **No self-review credit.** The author cannot independently review their own change. Contributors who authored commits or materially contributed to the change are ineligible where separation-of-duties policy requires an independent reviewer.
2. **Identity is evidence, not a label.** Distinguish human reviewers, authors, commit authors, contributors, bots, GitHub Apps, teams, and delegated identities using provider-sourced identity and membership evidence. Unknown or unverifiable identity is not independent by default.
3. **Exact-revision binding.** Every review and required check is correlated with exact base SHA, head SHA, changed-file manifest, and policy version. A review of an earlier head is stale after the change moves.
4. **Independent review is not authorization.** A sufficient review disposition does not satisfy #1011 and cannot authorize a merge, workflow dispatch, release, credential change, mirror write, or production operation.
5. **Evidence over status labels.** A green check or approval label alone is insufficient. Record which evidence was examined, its source, freshness, scope, and limitations.
6. **No duplicate authority.** GitHub/GitLab remain authoritative for review submissions and identity records; CI systems remain authoritative for check results; #1011 remains the authorization authority; #1168/#1175 remain registry and workflow-binding authorities.

## Inputs and evidence model

The review packet binds together:

- Repository, PR/MR identifier, base and head commit SHAs, changed paths, and canonical diff digest.
- Author and commit-contributor identities, including automation identities and provenance.
- Review submissions, reviewer identities, team membership where relevant, review state, dismissal state, and timestamps.
- Required CI, test, security, policy, and artifact evidence for the change's risk class.
- Applicable review policy version, protected-path rules, reviewer eligibility, and required reviewer count.
- A reference to any #1011 authorization decision as separate evidence only.

Provider adapters preserve source IDs and URLs, distinguish missing data from negative evidence, and fail closed when identity or provenance cannot be established. **The current offline evaluator does not authenticate these claims:** its `identity_verified` and check-result fields are caller-supplied assertions. Its output therefore states `evidence_validation_scope=caller_supplied_claims_only` and `provider_evidence_verified_by_engine=false`; a sufficient result is not proof that GitHub/GitLab identities or checks were independently fetched or verified.

## Decision model

The engine emits one of four evidence dispositions:

| Disposition | Meaning |
|---|---|
| `sufficient` | Required independent reviewers and exact-head evidence meet the applicable policy. |
| `insufficient` | Evidence is incomplete, stale, or does not meet reviewer-count or coverage requirements. |
| `blocked` | Identity, provenance, policy, or evidence integrity cannot be established safely. |
| `changes_requested` | A valid review requests changes; the change is not review-complete. |

Each disposition includes deterministic reason codes, reviewer eligibility results, evidence references, policy/evaluator versions, timestamps, and a digest of the evaluated change. Re-evaluation after a new commit creates a new evidence packet; it must not silently carry forward an approval for a different head.

## Independence policy

- The PR/MR author is never counted as an independent reviewer.
- A commit author or material contributor is excluded where the configured separation-of-duties rule requires a reviewer outside the contributor set.
- A bot, app, or agent cannot count as a human reviewer unless a separately approved policy explicitly defines that reviewer class and its trust/provenance requirements.
- A reviewer's own automation or delegated identity must not disguise self-review.
- Required reviewer count and eligibility are policy inputs, not hard-coded assumptions.
- Team membership and organization affiliation are evaluated as-of the review timestamp when provider evidence permits; missing historical membership evidence is reported as unknown, not guessed.
- Dismissed, stale, superseded, or head-mismatched reviews do not satisfy current review requirements.

## Outputs and non-goals

The engine produces an auditable review-evidence packet and a read-only disposition. It does not:

- Approve or submit reviews on behalf of a human.
- Add, remove, or impersonate reviewers.
- Merge or enable auto-merge.
- Dispatch workflows or modify protected workflow files.
- Grant #1011 authorization or alter branch protection, CODEOWNERS, or repository policy.
- Publish releases, rotate credentials, propagate mirrors, or write to downstream repositories.
- Treat successful CI as a substitute for independent human review where policy requires a human.

## Integration sequence

1. Accept engine and capability records through the canonical #1168 manifest contract.
2. Define provider-neutral review, identity, team-membership, changed-file, and check-evidence schemas with GitHub/GitLab fixture data.
3. Implement an offline evaluator with deterministic reason codes and tests for self-review, contributor overlap, bot identity, stale head, dismissed review, missing evidence, ambiguous team membership, and policy changes.
4. Add read-only GitHub and GitLab evidence adapters using existing provider APIs; preserve provider IDs and provenance.
5. Bind the evaluator to a validation-only workflow first. #1175 must verify the actual invocation and exact-head evidence contract before the binding is accepted.
6. Only after independent review of the evaluator and its policy should a future policy integration consume its disposition. It remains separate from #1011 and must not merge or dispatch.

## Current status

This is a pending registry and contract proposal on a draft PR stacked on the installation-engine proposal. The offline deterministic evaluator, request schema, fixture, and unit tests are now included. The existing Validate Config pull-request workflow provides a validation-only binding by running the repository pytest suite, including these evaluator tests. Provider evidence adapters and an operational workflow binding remain missing; no approval bot, merge gate, or production policy enforcement is claimed. The proposal itself requires independent review before acceptance.

## Read-only GitHub evidence collector (initial adapter)

The feature branch now includes `scripts/github_review_evidence.py`, a bounded, read-only GitHub REST collector. It retrieves the PR metadata, commit contributors, review submissions, changed-file manifest, and check runs for the exact PR head. It re-reads PR metadata after collection and fails closed if the head changes during pagination. Pagination is bounded and restricted to `api.github.com`; requests use GET only. A read-only token may be supplied through `GITHUB_TOKEN` or an injected test transport; the token is never included in output.

The adapter is deliberately **not yet an approval evaluator or operational gate**. It preserves GitHub account IDs, logins, account types, source URLs, review commit SHAs, check-run head SHAs, and the changed-file list. It does not equate a GitHub `User` account with a verified natural person, and it explicitly leaves required-check policy unknown because branch-protection/ruleset evidence has not been collected. Team membership, delegated identities, and organization policy are not inferred. Missing contributor identity, malformed provider responses, pagination errors, and a moving PR head fail closed.

Offline tests use an injected fake transport and cover successful collection, head movement, API failure, invalid request parameters, and rejection of pagination links outside GitHub. The adapter has no workflow binding, no credentials configured by this change, no write endpoints, and no authority under #1011. Its output is provider-sourced evidence for a later schema/evaluator integration step; it must not be treated as independent human approval.

### GitHub evidence packet contract

The collector output is now constrained by `schemas/github-review-evidence.schema.json` (Draft 2020-12). The schema is intentionally strict: it rejects unknown fields, malformed revision SHAs, any claim that a GitHub account establishes a natural person, any invented required-check policy or branch-protection result, and any execution/authorization/write capability. Review and check records retain provider source URLs and exact revision identifiers. Schema tests validate both a representative packet and adversarial attempts to overstate the collector's authority.

This schema does **not** convert raw GitHub evidence into the offline evaluator's request format. In particular, the collector cannot determine which checks are required because branch-protection/ruleset evidence is not yet collected; mapping every observed check to `required=true` would be unsafe. A provider-to-evaluator adapter therefore remains blocked until required-check policy, historical reviewer/team identity evidence, and explicit fail-closed conversion rules are available.

### Base-branch policy inspection (2026-12-25)

A read-only inspection of the repository's active rulesets found one active branch ruleset named `main`. Its ref condition is `~DEFAULT_BRANCH`, and its required status checks are `CI Required` and `PR Gate`. PR #1613 targets `feat/agnostic-git-repo-installer-engine-20261220`, not the default branch, so this ruleset does not establish the required-check policy for the PR's actual base branch. The branch-protection endpoint for that feature branch returned HTTP 403 (`Resource not accessible by integration`); this is an access limitation, **not evidence that branch protection is absent**. The collector must therefore continue to emit `required_checks_policy: unknown` and must not promote observed check runs into required checks. A future adapter needs an authoritative, permissioned policy source for the exact base ref before it can construct evaluator inputs.


## Shared review intent and required-action integration

The request contract now accepts the optional shared `review_intent` declaration
(version `1.0.0`) defined by the Agnostic Reviewer Evidence Engine. It describes
review kinds, mode, scope, expected outputs, required follow-up actions, and
completion evidence. Requests without the field remain compatible and produce
`review_intent_status=not_declared`; the engine does not infer missing intent.

For a valid declaration, the independent-review evidence packet preserves the
intent and emits a required-action plan with a permitted actor and execution
boundary for each action. The engine remains read-only: it does not post comments,
request changes, update branches, submit approvals, resolve discussions, merge,
or close changes. All provider mutations require separate operation-bound #1011
authorization. Approval submission is restricted to an eligible human reviewer;
merge additionally requires independent human approval and separate #1011
authorization. Invalid or unsupported intent is rejected fail-closed.
