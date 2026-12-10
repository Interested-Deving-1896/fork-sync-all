# Agnostic AI-Agent and Human Access-Tier Engines

Status: proposed architecture baseline  
Tracking issues:
- AI Agent Admin Engine: #1515
- Human Admin Engine: #1516
- AI Agent Management Engine: #1517
- Human Management Engine: #1518
- AI Agent Guest/Read-Only Engine: #1519
- Human Guest/Read-Only Engine: #1520

## Purpose and taxonomy

These six capabilities form three access tiers, each with distinct AI-agent and human implementations:

| Tier | AI-agent engine | Human engine | Primary responsibility |
|---|---|---|---|
| Admin | #1515 | #1516 | Governance, configuration, identity/role administration proposals and access review |
| Management | #1517 | #1518 | Day-to-day operational lifecycle, health, work coordination and handoffs |
| Guest / Read-only | #1519 | #1520 | Narrowly scoped, non-mutating inspection and evidence visibility |

The tiers are not a universal ranking of trust. A principal receives only explicitly granted capabilities for a specific resource, purpose and time window. AI-agent and human principals are distinct security identities; neither inherits the other's credentials, permissions or trust.

## Existing FSA owners remain authoritative

- #1011 Global Authorization Gate: sole authorization and mutation-policy authority.
- #905 identity and credential integrations: authoritative principal identity and opaque credential references.
- #1168 canonical engine/capability manifest: no parallel registry.
- #1161/#1171 agent/model/harness identity and capability declarations.
- #1485 AATIE: provider/agent/tool adapter integration and conformance.
- #1501 AAIRE: recommends task-suitable eligible AI agents; does not administer or authorize them.
- #1502 AHRE: recommends human involvement and role-level routing; does not administer people or grant access.
- #1386 Chainloader: agent delegation and tool-call orchestration.
- #1015/#1163 runner lifecycle, capacity, health, isolation and load balancing.
- #1319 Recommended Continuation: general next-operation recommendations.
- #1330 context continuity and bounded handoff.
- #1237/#1248 canonical operation identity, evidence and reporting.
- #1035 loop detection and no-progress telemetry.
- #1200 unified Dashboard management surface.
- Existing GitHub organization/team permissions, SSO/IAM, CODEOWNERS, branch protection and notification systems remain their own sources of truth.

No engine in this proposal may create a competing identity directory, credential store, permission database, runner scheduler, event journal, notification service, agent registry or authorization authority.

## Tier 1 — Admin

### AI Agent Admin (#1515)

Governance of AI-agent/provider enrollment, qualification state, provenance, policy/configuration references, compatibility profiles, revocation proposals and agent-related access review.

It consumes canonical agent and harness registries and AATIE qualification evidence. It does not invoke providers, hold raw credentials, self-approve, administer human identities or mutate production configuration in the MVP.

### Human Admin (#1516)

Governed administration of human principals, groups, role assignments and access-review evidence using authoritative IAM, SSO, GitHub organization/team and repository permission sources.

It produces read-only inventories and proposals for onboarding, role changes, suspension or offboarding. It does not create a local identity directory, reset credentials, invite users or change permissions in the MVP.

### Shared admin controls

- Separation of duties: requester, reviewer and approver are distinct where required.
- Time-bounded, scoped administrative roles and explicit elevation.
- Source provenance, policy version, target, expiry and immutable audit evidence.
- No self-approval or AI-agent impersonation of human administrators.
- Mutations require #1011 authorization and the authoritative source system's own controls.

## Tier 2 — Management

### AI Agent Management (#1517)

Operational observation and coordination for qualified agents, harnesses and approved execution profiles: health, readiness, compatibility, availability, leases, quotas, concurrency, degradation, draining and recovery proposals.

It consumes AATIE, Chainloader and runner lifecycle evidence. It does not administer enrollment/policy, select task-suitable agents, create a second scheduler or autonomously restart/upgrade/revoke production agents in the MVP.

### Human Management (#1518)

Operational coordination of human work participation: role/team work queues, review and decision handoffs, acknowledged ownership, due dates and policy-backed escalation status.

It consumes AHRE recommendations, authoritative role metadata and context handoff contracts. It does not become an HR/performance system, rank people, infer competence/availability, or automatically assign work, notify people or request reviews in the MVP.

### Shared management controls

- Management is operational coordination, not administrative privilege.
- Use authoritative sources for health, capacity, ownership and due dates.
- Keep agent execution scheduling with existing Chainloader/runner owners.
- Preserve explicit unknowns, disagreement, abstention and stale data.
- Deduplicate repeated handoffs and escalation requests.
- Any write or lifecycle mutation requires #1011 and the owning system's preconditions.

## Tier 3 — Guest / Read-only

### AI Agent Guest/Read-Only (#1519)

A registered AI-agent principal receives only allowlisted, schema-validated read operations over explicitly scoped resources and fields. Enforce repository/resource scope, data classification, field filtering, response limits, provenance, freshness, rate limits, expiry and revocation.

No writes, comments, reviews, assignments, workflow dispatch, shell, arbitrary filesystem, browser or network access. No ambient human credentials or secrets. Read-only calls still require explicit #1011 authorization.

### Human Guest/Read-only (#1520)

A human guest/observer receives read-only projections of explicitly shared resources and evidence. Scope may include selected repositories, workflows, issues, pull-request metadata, documentation and dashboards, subject to field-level filtering and data classification.

No writes, comments, reviews, approvals, assignments, notifications, workflow dispatch, merges, deployments or configuration changes. Guest status never implies broad read access; use authoritative IAM/sharing systems and #1011 authorization.

### Shared guest controls

- Default deny; allowlist exact resources, fields, purposes and validity windows.
- Strict non-mutating API surface; deny unknown operations.
- No credential inheritance or privilege escalation.
- Explicit redaction, partial/denied/stale/unsupported outcomes.
- Auditable access, bounded response size, rate limits, expiry and revocation.
- No inference of identity or permissions from display names or prior activity.

## Cross-tier security model

The six engines share contracts and evidence but not identities or privileges.

A simplified access decision is:

`principal identity + principal class + role + capability + resource scope + purpose + policy + expiry -> #1011 authorization decision`

A role or tier is not itself an authorization grant. A recommendation is not an approval. A successful read does not imply write permission. A previous decision applies only to its exact scope and validity period.

Treat agent output, provider metadata, remote repository content and tool results as untrusted data. Never expose secrets, private keys, tokens, auth headers or unnecessary personal information in prompts, logs, evidence or handoff bundles.

## Delivery sequence

1. Inventory canonical IAM, agent registry, AATIE, runner, dashboard, notification and authorization contracts.
2. Define versioned principal-class, role/capability, scope, admin proposal, operational status, guest projection and audit schemas.
3. Build offline/mock conformance tests for privilege escalation, cross-principal credential leakage, scope escape, stale evidence, separation of duties, revocation, field leakage, non-mutating behavior and audit completeness.
4. Deliver read-only inventories, status views and scoped projections first.
5. Add proposal-only administrative and operational workflows.
6. Add source-system write adapters only as separately authorized capabilities with exact target and human approval where required.
7. Register each engine as pending in #1168; promote only after exact-head CI, conformance and security review.

## Acceptance criteria

- No duplicated identity, registry, authorization, runner, event journal or notification systems.
- AI-agent and human principal classes remain cryptographically and logically distinct.
- Least privilege, resource scope, field filtering, expiry and revocation are enforced.
- Admin, management and guest capabilities cannot silently cross tiers.
- All protected mutations remain blocked absent #1011 authorization and source-system controls.
- Guest interfaces are demonstrably non-mutating.
- Evidence and audit records are revision-pinned, secret-free and privacy-minimized.
- Offline tests cover negative paths and fail closed on unknown or stale mandatory evidence.
- No production identities, credentials, permissions, agents or people are changed by the initial implementation.

This document establishes architecture and ownership boundaries. It does not claim the six engines are implemented, registered, enabled or connected to live identity/provider systems.
