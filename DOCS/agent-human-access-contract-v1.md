# Agent and Human Access Contract v1

The machine-readable envelope is `schemas/agent-human-access-contract.schema.json`.

## Purpose

This is a shared, versioned request/evidence contract for the six access-tier engines:

| Tier | AI-agent engine | Human engine | v1 capabilities |
|---|---|---|---|
| Admin | #1515 | #1516 | `read`, `propose_admin_change` |
| Management | #1517 | #1518 | `read`, `coordinate_work`, `propose_operation` |
| Guest / Read-only | #1519 | #1520 | `read` only |

The contract distinguishes `principal_class=ai_agent` from `principal_class=human`. They are never interchangeable identities and do not inherit each other's credentials or permissions.

## Authorization is external

Every request carries an explicit reference to the Global Authorization Gate (#1011), including its policy revision, decision reference and outcome. The access-tier engines do not make authorization decisions. A role, tier, recommendation or previous successful request is not an authorization grant.

The v1 capability names are deliberately proposal-oriented:
- `propose_admin_change` does not mutate identity, credentials, provider registration or permissions.
- `propose_operation` does not dispatch, provision, restart, merge or deploy.
- `coordinate_work` does not assign people, notify reviewers or approve work.
- `read` is still restricted by exact resource scope, field allowlist, purpose, classification, expiry, rate limits and #1011 authorization.

Guest/read-only principals are structurally limited to `read`. Management principals cannot request administrative proposals. Admin-tier principals cannot use operational coordination capabilities through this contract.

## Data minimization and evidence

- `credential_ref` is an opaque reference only. Raw secrets, tokens, passwords and private keys are prohibited.
- `resource_scope` is explicit and bounded; it is not a wildcard permission.
- `field_allowlist` supports least-privilege projections.
- `target_revision`, source references, observation time and freshness make evidence reviewable and reproducible.
- Stale, unknown or conflicting evidence must not be silently treated as current.
- Personal information should be minimized; role/team references are preferred to unnecessary individual details.

## Ownership

This contract does not create a new IAM, credential, authorization or audit system:
- #1011 owns authorization.
- #905 owns identity and credential integrations.
- #1168 owns the canonical engine manifest.
- #1237/#1248 remain the canonical operation/evidence owners.
- #1501/#1502 remain recommendation engines.
- #1485 remains the adapter integration and qualification owner.
- #1386 remains delegation orchestration.

## Qualification

The schema is a contract baseline, not an access-control implementation. The accompanying tests assert the critical schema boundaries. Before live integration, add full JSON Schema instance validation in the canonical CI environment, cross-engine negative conformance fixtures, source-system adapter tests, and security review. All six engines remain read-only/proposal-only until their separate implementation and #1011 authorization paths are qualified.
