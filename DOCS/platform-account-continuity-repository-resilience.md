# Agnostic Platform Account Continuity & Repository Resilience Engine

## Purpose

The Agnostic Platform Account Continuity & Repository Resilience Engine (APACRRE) reduces the operational impact of a platform account becoming suspended, restricted, compromised, inaccessible, or otherwise unavailable. It treats account availability as an external dependency—not as a guarantee—and helps FSA preserve independently verifiable copies, alternate access paths, recovery evidence, and service-continuity plans.

This engine is provider-neutral. GitHub is one provider among GitLab, Forgejo, Gitea, Codeberg, and other supported systems.

## Problem model

An account restriction can simultaneously affect:
- repository visibility and clone/fetch access;
- CI/CD, deployment, package publication, and hosted automation;
- OAuth-based sign-in and third-party integrations;
- issue, review, release, and audit-history access;
- downstream users who depend on public repositories or artifacts;
- the ability to collect evidence and appeal the restriction.

A restriction is not proof of an erroneous provider decision. FSA records observed symptoms and evidence without assuming cause, fault, or entitlement to reinstatement.

## Responsibilities

1. **Dependency inventory** — map repositories, CI, deployments, package registries, OAuth/SSO, webhooks, automation identities, and other services to their platform/account dependencies.
2. **Independent custody** — define verified exports or mirrors under separately controlled provider accounts, plus offline backups where appropriate. A mirror is useful only if it can be accessed independently of the restricted account.
3. **Continuity objectives** — record recovery-time and recovery-point objectives, backup cadence, last successful verification, and known coverage gaps.
4. **Access alternatives** — document non-GitHub authentication and emergency administrative access for critical services. Never store passwords, tokens, recovery codes, private keys, or session cookies in manifests.
5. **Evidence preservation** — maintain timestamps, immutable/exported audit evidence, repository identifiers, object/ref digests, provider notices, and appeal case references where lawfully available. Redact personal data and secrets.
6. **Impact assessment** — identify affected repositories, consumers, pipelines, deploys, packages, OAuth clients, and service dependencies.
7. **Recovery planning** — generate bounded, reviewable proposals for restoring service from independently held copies, redirecting integrations, or switching providers.
8. **Post-recovery verification** — verify repository integrity, access paths, CI, artifact availability, deployment behavior, and consumer reachability before declaring recovery complete.

## Inputs and evidence quality

The initial implementation is an offline policy-manifest validator. It does not inspect provider accounts or verify live backups. Future read-only collectors may enrich the model with provider status, repository metadata, ref/object digests, workflow state, and independently-held backup evidence.

Every observation should distinguish:
- `declared`: supplied by a configuration owner;
- `observed`: read from a provider or system;
- `verified`: independently checked against an explicit criterion;
- `unknown`: unavailable, stale, inaccessible, or contradictory.

Do not convert missing evidence into a healthy status. Stale or inaccessible evidence remains unknown.

## Safety and authorization

- Default to offline validation and read-only discovery.
- Do not attempt to bypass a platform suspension, evade enforcement, impersonate an account holder, or automate appeals.
- Do not infer that a restriction is mistaken or make legal conclusions.
- Do not automatically transfer ownership, change DNS, rotate credentials, change OAuth clients, publish packages, deploy, alter repository visibility, or write to mirrors.
- Reconciliation produces a plan; execution requires explicit authorization under FSA #1011, provider-specific checks, bounded scope, and independent review.
- Credential rotation, account recovery, external provider writes, production failover, and mirror propagation remain separately authorized high-impact operations.
- Keep evidence minimal, access-controlled, retention-bounded, and free of secrets.

## Relationship to other FSA engines

- **AMCIE** models repository mirror-chain topology and its declared direction/authority. APACRRE consumes that topology to assess independent custody and account concentration risk.
- Existing mirror/synchronization workflows remain the propagation executors; APACRRE does not create a competing mirror engine.
- **Infrastructure recovery** policies may plan CI/runner recovery; APACRRE supplies account/provider availability context.
- **Authorization Gate #1011** remains authoritative for all writes and high-impact operations.

## Initial scope and limitations

The first slice includes a JSON Schema Draft 2020-12 contract, an illustrative policy manifest, an offline standard-library validator, and regression tests. It validates declared recovery coverage and explicitly reports that live backups and alternate access have not been verified. It does not call provider APIs, enumerate repositories, copy data, create mirrors, test credentials, or perform failover.

## Source and design rationale

The design is informed by Mike Henken's account-suspension case study, including its discussion of repository visibility, Actions/CI, OAuth dependencies, downstream availability, appeal evidence, and independent copies. The author's account flag was reported removed on November 30, 2026; the case is used as a resilience scenario, not as proof that every restriction is erroneous: https://mikehenken.com/writing/github-account-suspended/
