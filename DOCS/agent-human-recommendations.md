# Agnostic AI Agent and Human Recommendations Engines

Status: proposed architecture and contract baseline  
Canonical issues: [AAIRE #1501](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1501) · [AHRE #1502](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1502)

These are two complementary, read-only recommendation engines. They answer different questions and must not become hidden execution or authorization paths.

## Responsibility split

| Engine | Question answered | Owns |
|---|---|---|
| Agnostic AI Agent Recommendations Engine (AAIRE) | Which eligible AI agent, harness and execution profile best fits this task, and why? | Evidence-backed candidate eligibility, suitability ranking, trade-offs and alternatives |
| Agnostic Human Recommendations Engine (AHRE) | When is human judgment needed, what decision is required, and which authoritative role should handle it? | Human review/approval/clarification/decision/handoff/escalation recommendations |
| Recommended Continuation Engine (#1319) | What is the best next operation in this workstream? | General next-action planning and continuation ordering |
| Global Authorization Gate (#1011) | Is this protected operation authorized? | Sole authorization and mutation policy decision |
| AATIE (#1485) | How is a provider/agent/tool integrated and qualified? | Provider adapters, integration contracts and conformance |
| Chainloader (#1386) | How are tools invoked and agents delegated/chained? | Delegation orchestration, bounded fan-out and aggregation |
| MCP Engine (#1257) | How is the MCP protocol served/projected? | MCP protocol gateway and capability projection |

## Shared design principles

Both engines:
- consume canonical, versioned registries, capability evidence, operation IDs and evidence references rather than creating parallel stores;
- are read-only and recommendation-only in their initial delivery;
- pin target/source revisions, policy/rule versions, evidence provenance and evaluation time;
- distinguish verified fact, inference, recommendation, unknown and human decision;
- fail closed when mandatory evidence is missing, stale, contradictory or insufficient;
- return rationale, limitations, alternatives and confidence without fabricated numerical precision;
- emit normalized secret-free operation telemetry for #1035, using the canonical evidence/journal owners;
- use #1330 for bounded context handoff and never pass credentials or entire context windows by default;
- remain pending in #1168 until exact-revision conformance and security evidence is accepted.

## AAIRE — AI Agent Recommendations

### Inputs

A versioned task profile identifies the task objective, scope, immutable target revision, required/optional capabilities, task class, tool/interface requirements, data classification, runner isolation, context/latency/deadline constraints, budget ceiling, policy restrictions and operator-pinned preferences.

Candidate evidence is consumed from:
- #1161's canonical AI product/agent registry and fit matrix (audit the delivered state; do not recreate it);
- #1171's separately versioned model, agent, harness and runner capability declarations;
- #1485's adapter provenance and qualification state;
- #1015's runner health, capacity and isolation evidence;
- existing quota/cost and policy owners.

### Evaluation order

1. Validate task profile and evidence freshness.
2. Exclude candidates that are unqualified, revoked, stale, unavailable, incompatible, insufficiently isolated or unable to meet mandatory data-handling constraints.
3. Rank only eligible candidates using deterministic, explainable criteria.
4. Return trade-offs, excluded candidates/reasons, alternatives, confidence and missing evidence.
5. Mark recommendations stale when source revisions, health, quota or policy change.

The engine must not rank on marketing claims, badge presence, registry presence alone, provider name, or unverified self-reported outcomes. No comparable evidence means unknown/insufficient evidence, not invented precision.

### Output

A versioned recommendation includes task/recommendation IDs; exact provider/model/agent/adapter/harness/runner identity and revisions; eligibility; dimension breakdown; evidence refs and freshness; cost/latency/availability with sources and uncertainty; risks, limitations, alternatives and required policy/human gates; and explicit `recommendation_only=true`, `authorization_granted=false`.

AAIRE does not invoke an agent, select a privileged fallback silently, provision a runner, spend quota or dispatch work. Chainloader may consume its output as advisory input under existing policy.

## AHRE — Human Recommendations

### Recommendation categories

- clarification required;
- human review recommended or required;
- approval required by authoritative policy;
- accountable decision required between verified alternatives;
- ownership handoff to an explicitly defined role/team;
- escalation under a documented blocker, incident, risk or deadline rule;
- no human intervention currently indicated, with caveats;
- insufficient evidence / unknown.

### Inputs

Consume task/operation state, verified blockers and risk classifications, policy and branch-protection requirements, CODEOWNERS and explicit team/role ownership metadata, authoritative deadlines/escalation rules, scoped prior decisions and their expiry, Claim Calibration findings, and bounded context references.

If ownership or permission data is unavailable, report an unknown or role-level recommendation. Do not guess a person's identity, availability or competence.

### Output

A versioned recommendation includes operation/task and target revision; category and required/optional status; exact decision question; required role/team and authoritative source or explicit unknown; supporting/contradicting evidence and freshness; alternatives, risk, prerequisites and consequence of deferral; policy-backed due/escalation condition; bounded handoff references; deduplication key; prior related decisions; confidence/limitations; and explicit `recommendation_only=true`, `approval_granted=false`, `authorization_granted=false`.

AHRE does not notify people, assign issues/PRs, request reviews, modify CODEOWNERS, change branch protection, approve, merge or deploy in its MVP. Future notification/review-request adapters require separate authorization and integration with the existing notification and identity owners.

## Privacy and safety

- Never use sensitive personal attributes or speculative behavioral profiling to rank AI providers or humans.
- Prefer role/team routing over individual identity.
- Minimize personal data and keep private messages and credentials out of evidence/handoff bundles.
- Preserve dissent, conflicting evidence and explicit abstention; do not manufacture consensus.
- A prior human decision applies only to its exact target, scope, policy and validity period.
- A recommendation, agent output, comment or inferred role is not authorization. #1011 and the owning protected workflow remain authoritative.

## Relationship with existing recommendation work

- #1319 remains the general Recommended Continuation Engine. It can identify that human review is a prerequisite, then consume AHRE's typed explanation of the decision class and role. It should not duplicate human ownership/approval recommendation logic.
- AAIRE recommends the agent/harness/execution profile; #1319 recommends the next operation. They exchange typed evidence, not ranking authority.
- #1314 can assess whether recommendation language is proportionate to evidence; it does not make the underlying selection or human decision.
- #1485 qualifies adapters; it does not rank task suitability.
- #1386 orchestrates delegation; it does not decide authorization.

## Delivery and qualification

1. Inventory canonical source data and current implementations before adding schemas.
2. Define strict task, candidate-evidence, recommendation and human-handoff schemas.
3. Build deterministic offline evaluators and fixtures.
4. Test stale/missing/conflicting evidence, false eligibility, capability mismatch, data classification, pinned choices, quota/health changes, false escalation, ownership gaps, stale decisions, deduplication and no-action outcomes.
5. Add read-only CLI/API/report consumers with privacy and redaction tests.
6. Integrate AAIRE as advisory input to Chainloader and AHRE as typed human-decision context for #1319/#1330.
7. Keep both registrations pending until exact-head CI, conformance, security review and evidence are complete.

This document is an architecture baseline, not a claim that either engine is implemented, registered, enabled or connected to live providers/people.
