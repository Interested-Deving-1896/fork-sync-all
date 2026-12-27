# Agnostic Ready-to-Merge Engine

## Status and intent

This proposal defines the provider-neutral **Agnostic Ready-to-Merge Engine (ARTM)**. ARTM audits open pull requests and merge requests, evaluates whether each candidate is demonstrably eligible to merge into its declared target branch, and produces an evidence-backed readiness register. It may prepare a separate review PR/MR containing a frozen, approved list of candidates. It never merges candidates itself.

The current milestone includes the policy/data contract and a deterministic offline evaluator. It does not yet include a complete cross-forge collector, scheduled auditor, shadow-mode audit runner, or approved report publisher.


## Implemented offline evaluator slice

The current implementation branch now includes `scripts/agnostic-ready-to-merge.py` and
`tests/test_agnostic_ready_to_merge.py`. The evaluator consumes a captured register
and emits a deterministic JSON report without network access, credentials, or writes.

Example:

```sh
python3 scripts/agnostic-ready-to-merge.py readiness-register.json \
  --max-age-seconds 3600 --output readiness-report.json
python3 -m pytest -q tests/test_agnostic_ready_to_merge.py
```

The first evaluator slice deliberately uses a strict contract: only open, non-draft
candidates targeting the configured default branch can be considered; every gate
must be affirmative; each passing gate must reference supporting evidence tied to
the exact candidate head SHA; and evidence timestamps must be timezone-aware,
not future-dated, and within the configured freshness window. Failed gates become
`not_ready`, pending gates become `waiting`, and missing, stale, mismatched,
contradictory, or unsupported evidence becomes `needs_attention`. The evaluator
does not trust an incoming candidate verdict.

This is an offline evaluator milestone, not yet a complete runtime engine. The
current adapter-neutral input still requires upstream collectors to establish
provider-specific required-check sets, mergeability, review eligibility and
dismissal semantics, unresolved discussions, branch protection/rulesets, base-SHA
freshness, and specialist policy evidence. Those inputs must be normalized by
provider adapters without losing provider semantics before the evaluator can
claim complete readiness. No live provider collector, scheduled audit, or report
PR/MR publisher is enabled by this change.

## Purpose

ARTM answers:

- Which open PRs/MRs target the intended integration branch (normally `main`)?
- Which candidates satisfy every applicable merge-readiness requirement right now?
- Which candidates are blocked, waiting, stale, conflicting, unknown, or excluded, and why?
- What exact evidence, commit, target branch, policy version, and observation time support each classification?
- Which explicitly approved candidates should appear in a consolidated readiness report?

“Ready” is a time-bounded evidence verdict, not a promise that the candidate will remain ready. The source PR/MR must be re-evaluated immediately before any eventual merge operation.

## Terminology and scope

- **Candidate:** one open PR/MR and its exact head SHA, base branch, and provider identity.
- **Target branch:** the branch the candidate proposes to update. The default policy target is `main`; other targets require explicit policy configuration.
- **Ready:** all required, current, authoritative checks and policy conditions are affirmatively satisfied.
- **Not ready:** a known requirement is unsatisfied.
- **Needs attention:** evidence is incomplete, stale, contradictory, unsupported, or not authoritative enough to decide.
- **Excluded:** outside the configured audit scope or intentionally excluded by policy.
- **Readiness register:** immutable snapshot of candidates, verdicts, evidence references, and reasons.
- **Approved candidate set:** an explicit, human-approved selection from a particular register revision. It is not equivalent to all candidates classified ready.

## Readiness gates

A candidate may be classified `ready` only when all applicable gates pass:

1. **Identity and scope**
   - The PR/MR is open, not merged, and not a draft/WIP.
   - The source repository/project and target repository/project are identified.
   - The base branch matches the configured target (normally `main`).
   - The head SHA and base SHA are captured and remain unchanged during evaluation.
   - The candidate is not a duplicate, superseded item, or excluded by policy.

2. **Mergeability**
   - The provider reports a definitive mergeable state, not `unknown`, `checking`, or a null value.
   - No merge conflict exists.
   - Required branch protection and ruleset constraints are known and satisfied.
   - The candidate is not blocked by a merge queue or provider-specific prerequisite.

3. **Validation**
   - Every required status check and workflow for the exact head SHA has completed successfully.
   - Required checks are not skipped, neutral, cancelled, timed out, stale, or missing unless the governing policy explicitly and safely defines that outcome as acceptable.
   - Required test, build, security, schema, policy, and quality gates pass.
   - The evaluator distinguishes required checks from optional informational checks; it must not infer the required set from whichever checks happen to report.

4. **Review**
   - All required human/team approvals are present and current.
   - No blocking change request remains.
   - Required review threads are resolved.
   - Required independent review has been completed by an eligible reviewer.
   - The author/contributor cannot satisfy a required independent-approval rule by self-approval.
   - Approval freshness and dismissal rules are respected after new commits or material changes.

5. **Policy and authorization**
   - The candidate satisfies repository and organization policy, including signed-commit, linear-history, conversation-resolution, CODEOWNERS, and other configured requirements where applicable.
   - No policy, security, license, provenance, or dependency blocker remains.
   - ARTM does not grant merge authorization. #1011 Global Authorization Gate and all operation-specific authorization remain authoritative.
   - A readiness verdict or inclusion in a report does not authorize merge, queue entry, auto-merge, or branch mutation.

6. **Freshness and consistency**
   - Evidence is tied to exact provider-qualified PR/MR identity, head SHA, base SHA, and policy version.
   - Evidence is within its source-specific freshness window.
   - No newer commit, review dismissal, failing check, branch update, policy change, or provider state transition invalidates the assessment.
   - Conflicting sources are preserved and resolved only through explicit authority rules; unresolved conflict means `needs_attention`.

## Verdict model

The normalized verdicts are:

- `ready`: all required gates are affirmatively satisfied with fresh evidence.
- `not_ready`: one or more known hard requirements fail.
- `waiting`: a required check, review, merge queue, or external prerequisite is still pending.
- `needs_attention`: evidence is missing, stale, contradictory, unsupported, or indeterminate.
- `excluded`: outside scope or excluded by an explicit policy rule.

Every verdict includes reason codes, gate-level results, evidence references, assessment time, expiry, engine/policy versions, exact head/base SHAs, and a recommended next step. Unknown is never promoted to ready. A skipped check is not a pass.

## Consolidated readiness PR/MR

ARTM may create a distinct report PR/MR containing a frozen list of candidates that were explicitly approved for inclusion. The report should include:

- register ID and immutable register revision;
- target branch and scope;
- each candidate's provider, repository/project, PR/MR number, URL, title, head SHA, base SHA, and target branch;
- gate summary and evidence references;
- assessment timestamp and expiry;
- approving actor/decision reference and policy version;
- explicit statement that the report is informational and does not merge or authorize merging any listed candidate.

The report publisher must be idempotent, avoid duplicate report PRs/MRs for the same register revision, and update only its own report branch/PR/MR. It must never alter candidate branches, change candidate metadata, request auto-merge, enqueue merges, or merge any candidate. A changed candidate invalidates its prior entry and requires a fresh assessment and a new report revision.

The report must not silently select every ready candidate. The approved candidate set is a separate explicit selection step, recorded with actor, timestamp, rationale, and register revision. If no approved candidates exist, no report PR/MR is created.

## Relationship to existing FSA capabilities

ARTM composes existing specialist engines rather than duplicating or replacing them:

- Agnostic Current Disposition Engine: evidence-backed current-state assessment and freshness.
- Agnostic Pull Request / Merge Request engines and layered PR/MR, branch, and head gates: provider lifecycle and candidate identity.
- Agnostic Reviewer and Independent Reviewer engines: review eligibility, independence, approvals, and unresolved feedback.
- Exact-SHA commit/check and workflow evidence collectors: authoritative CI evidence.
- CI quota, platform health, forge capacity, and agent-budget governors: explain pending/deferred validation without misclassifying it as success.
- Policy, security, provenance, license, and dependency engines: specialist blockers.
- #1011 Global Authorization Gate: authoritative authorization boundary.

Provider-specific semantics must be represented by explicit GitHub/GitLab adapters. A GitHub check suite, GitLab pipeline, approval rule, merge train, or branch protection rule must not be flattened into a misleading common boolean without retaining its source semantics.

## Safety boundary

ARTM is read-only with respect to candidate PRs/MRs and their source branches. The optional report publisher may create/update only a dedicated report branch and its own report PR/MR, within existing authorization and repository policy. It cannot:

- merge, squash, rebase, close, approve, or modify candidate PRs/MRs;
- push to candidate source branches or change their target branches;
- enable auto-merge, enqueue merges, or dispatch protected workflows;
- bypass #1011, branch protection, required reviews, merge queues, or specialist governors;
- rotate credentials, release, deploy, activate production, or propagate mirrors.

A future merge executor, if ever proposed, must be a separate engine with a separate authorization contract and explicit operation-specific approval. ARTM must remain a verifier and report planner.

## Delivery stages

1. Contract, schema, fixtures, verdict vocabulary, and policy defaults.
2. Deterministic offline evaluator using captured provider-neutral candidate/evidence fixtures.
3. Unit tests for all gates, missing/stale/conflicting evidence, changed SHAs, and fail-closed behavior.
4. Read-only GitHub and GitLab collectors with exact-SHA evidence and pagination.
5. Shadow-mode repository-wide audits; no candidate writes.
6. Human-approved, idempotent readiness-register report PR/MR publisher.
7. Independent review, provider parity, operational monitoring, and only then separately authorized integration.

## Acceptance criteria

- Audits all in-scope open PRs/MRs across configured providers and paginates without silently truncating.
- Evaluates each candidate against its declared target branch and configured policy; defaults to `main`.
- Requires exact-SHA, fresh, authoritative evidence for every required gate.
- Distinguishes ready, not-ready, waiting, needs-attention, and excluded.
- Unknown, missing, skipped, stale, conflicting, or unsupported evidence can never yield `ready`.
- Records complete provenance, reason codes, timestamps, expiry, policy version, and candidate SHAs.
- Reassesses on head/base changes and immediately before any future merge workflow.
- Report PR/MR includes only an explicitly approved candidate set and is idempotent.
- No candidate PR/MR or source branch is mutated; no merge is performed.
- #1011 and independent-review requirements remain intact.


## Shared review intent and required-action integration

ARTM consumes the optional `review_intent` contract introduced by the Agnostic
Reviewer Evidence Engine (version `1.0.0`). A candidate may declare review
kinds, review mode and scope, expected outputs, required follow-up actions, and
completion evidence. Existing registers without this field remain compatible
and are reported as `not_declared`; the evaluator never infers a review request.

For a valid declaration, ARTM carries the intent into its candidate report and
emits a per-action plan identifying the permitted actor and execution boundary.
This makes readiness reports explain whether the next step is a branch update,
comment, validation rerun, independent-review request, merge-readiness assessment,
or another declared action. The plan is advisory only: ARTM does not perform
comments, branch or commit updates, approvals, discussion resolution, merges,
or closes. Each provider mutation remains subject to separate operation-bound
#1011 authorization. Approval submission is human-reviewer-only, and merge
requires independent human approval plus separate authorization. Malformed or
unsupported intent fails closed as `needs_attention`.

The independent-review implementation currently resides on its stacked
installation-engine feature branch (PR #1613 targets that branch rather than
`main`). That branch has separately been updated to consume the same versioned
contract. The conformance test compares the reviewer and readiness engines on
this branch and automatically includes independent review once its stacked
implementation is present; it does not claim that independent review is already
active on `main`.
