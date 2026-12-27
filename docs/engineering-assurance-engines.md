# FSA Engineering Assurance Engine — architecture and lifecycle contract

Issue: [#1272](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1272)  
Related policy foundation: [#1254](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1254)  
Lifecycle owner: [#962](https://github.com/Interested-Deving-1896/fork-sync-all/issues/962)  
Authorization owner: [#1011](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011)

## Purpose

Define the overarching **Engineering Assurance Engine**: a reviewable, provider-neutral chain from requirement to architecture, implementation, required checks, and independently verifiable integration evidence. The five capabilities below are coordinated sub-capabilities with versioned artifacts; they are not five independent control planes. A new umbrella assurance-record schema ties the artifacts to one lifecycle stage, immutable source revisions, readiness state, and the existing authorization decision reference.

The expanded production-assurance capabilities (pinned-action checks, protected-operation boundary contracts, production-enforcement assessment, lifecycle correlation, evidence readiness, structured assessment, and provider capability observations) are specified in [docs/production-assurance-lifecycle.md](production-assurance-lifecycle.md). These extend #962 and #1011 rather than creating parallel authorities.

## Engine ownership

| Engine | Owns | Must not own |
|---|---|---|
| Policy-Bundle JSON Schema Engine | Versioned policy-bundle schema validation and compatibility | Global authorization, policy activation, domain registries |
| Python Policy Evaluator Engine | Deterministic offline rule evaluation and explanation | Provider I/O, dispatch, writes, final authorization |
| Architectural Proposal Engine | Requirements traceability, alternatives, assumptions, architecture decisions, dependency/risk/migration plans | Silent approval or implementation mutation |
| Implementation Reviewable Engine | Bounded change packages: proposal link, base/head, diff inventory, tests, review and rollback metadata | Self-approval, branch-protection bypass, merge/release/deploy |
| Required Checks & Integration Evidence Support Engine | Required-check applicability, status normalization, immutable evidence binding, readiness report | Fabricated status, skipping required checks, performing protected actions |

The first two capabilities are implemented as the offline foundation in #1254 / PR #1263. This PR adds versioned proposal, implementation-review, integration-evidence, and umbrella lifecycle contracts, plus an initial pure-Python evidence-readiness evaluator. Provider evidence ingestion, lifecycle orchestration, review automation, and production enforcement remain separate integration work.

## Lifecycle

1. Discover and inspect — capture exact source revisions, repository/provider identity, existing contracts, and evidence.
2. Propose — create a versioned architectural proposal. Mark assumptions, unknowns, alternatives, and source citations explicitly.
3. Authorize — submit the proposed operation to the existing Global Authorization Gate (#1011).
4. Implement — create a bounded branch/commit/PR tied to the approved proposal revision.
5. Validate and review — run tests and required checks; collect review and security evidence.
6. Integrate — only through existing provider-native protections and authorized FSA execution paths.
7. Verify and reconcile — verify the exact integrated commit and target state; report gaps and stale evidence.

## Artifact contracts

- schemas/architectural-proposal-v1.schema.json defines a proposal with source revision, requirements, assumptions, decisions, component ownership, dependencies, risks, acceptance criteria, migration/rollback plans, unresolved questions, and provenance.
- schemas/implementation-review-packet-v1.schema.json binds a review packet to an approved proposal revision, base/head commits, PR, changed paths, requirement links, tests, risk, rollback, and independent review state.
- schemas/integration-evidence-v1.schema.json normalizes check/evidence states and binds each observation to an exact commit and source run. skipped, pending, cancelled, timed_out, neutral, and unavailable are not success.
- schemas/engineering-assurance-record-v1.schema.json is the umbrella lifecycle record. It joins proposal, policy evaluation, implementation packet, and evidence references to an exact source baseline, lifecycle stage, readiness state, and #1011 decision reference. `protected_action_permitted` is fixed to `false`: this record can never authorize a mutation.
- not_applicable requires an explicit applicability rule, owner, and reason. It cannot be inferred from a skipped job.
- Readiness is a derived report, not a mutation permission. Green evidence never authorizes merge, release, signing, deployment, publication, or installation by itself.

## Required-check semantics

| State | Meaning | Satisfies a required check? |
|---|---|---|
| success | Provider reports completed success on the exact bound revision | Yes, subject to freshness and scope |
| failure | Completed failure | No |
| skipped | Provider did not execute the check | No |
| pending | Still running or queued | No |
| cancelled | Execution cancelled | No |
| timed_out | Execution exceeded its time limit | No |
| neutral | Provider did not report success/failure | No, unless a reviewed contract explicitly defines a non-required informational check |
| unavailable | Evidence could not be retrieved or verified | No |
| not_applicable | Explicitly excluded by a versioned applicability rule | Only when that rule is approved and recorded |

A status is stale if its commit, PR head, workflow run, test suite, environment, target, or policy revision does not match the current operation contract. A rerun on a newer head does not validate an older head.

## Reviewability contract

Every implementation packet should include:
- proposal ID, revision, and digest;
- issue/requirement references and acceptance-criteria mapping;
- exact base and head commit SHAs;
- changed-file inventory and bounded scope statement;
- tests run, exact commands, and result/evidence references;
- required-check manifest and applicability decisions;
- risk, data/permission impact, and rollback plan;
- independent reviewer identity and decision;
- explicit merge/release/deployment authorization reference where relevant.

The implementation author cannot count their own approval as independent review. The engine may prepare a review package, but it must not self-approve.

## Security and trust boundaries

- User-supplied proposals, policy bundles, status summaries, and evidence are untrusted until validated and provenance-checked.
- Evidence must be redacted; never persist tokens, credentials, or secret-bearing URLs.
- Provider-reported status is an observation, not proof of downstream integration unless target-state evidence is also collected.
- Exact commit and target binding is mandatory. Mutable branch names alone are insufficient.
- Missing, contradictory, stale, malformed, or inaccessible evidence yields unverified, never ready.
- The Global Authorization Gate (#1011) remains the sole authorization authority.
- Domain engines retain their authoritative registries and operation semantics.
- No engine in this set performs a protected mutation merely because a proposal is approved or checks are green.

## Initial implementation sequence

1. Adopt and validate the four artifact schemas.
2. Add and test pure offline evaluators for evidence readiness; expand proposal and review-packet validators.
3. Add adversarial tests for stale/mismatched commits, missing required checks, skipped required jobs, self-approval, malformed evidence, and unapproved not-applicable decisions.
4. Add provider-neutral evidence adapters that normalize provider observations without changing their meaning.
5. Integrate with existing PR and CI lifecycle only after the repository-wide consumer and writer inventory.
6. Expose read-only summaries through existing FSA-API/UAAPI interfaces.
7. Keep merge/release/deploy operations behind #1011 and provider-native protection.

## Offline evidence evaluator

The pure-Python `fsa_assurance.evidence.assess_readiness` function assesses an already-collected evidence document against an expected commit and optional target, environment, and policy revision. It returns a sorted blocker list and a derived `ready` or `blocked` result. It requires one observation per required check, exact commit binding, successful status, redaction, valid observation timestamps, an unexpired freshness window, and a usable evidence source. A `not_applicable` check requires both a named applicability rule and a reason. Duplicate observations, stale evidence, mismatched scope, skipped jobs, and malformed states fail closed.

Example (offline; no provider calls):

```python
from fsa_assurance.evidence import assess_readiness

report = assess_readiness(
    evidence_document,
    expected_commit="0123456789abcdef0123456789abcdef01234567",
    expected_target="staging",
    expected_environment="ci",
    expected_policy_revision="policy-1",
)
assert report["protected_action_permitted"] is False
```

This evaluator is a readiness aid only. It does not fetch evidence, validate JSON Schema, update the source document, call #1011, or authorize any protected action. Provider adapters and lifecycle orchestration remain future integration work.

## Status

This document and schemas are a design/contract foundation, not a claim that runtime orchestration, provider adapters, or production enforcement are complete. The umbrella record is deliberately non-authoritative: it can report evidence and readiness but cannot grant permission. Implementation and enforcement require separate reviewable changes and exact-head validation.
