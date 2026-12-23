# Agnostic Assimilate & Incorporate Engine

## Purpose

The Agnostic Assimilate & Incorporate Engine (AAIE) is FSA's provider-neutral
intake, assessment, adaptation, and integration control plane. It gives FSA one
repeatable way to evaluate external or internal capabilities and decide whether
and how they should become part of the FSA ecosystem.

It is deliberately broader than dependency management or security scanning.
Inputs may include repositories, upstream projects, libraries, APIs, standards,
protocols, workflows, CI providers, build systems, AI-agent tools, datasets,
documentation, security advisories, and existing FSA engines.

**Assimilation is not blind copying. Incorporation is not automatic adoption.**
The engine preserves source attribution, provenance, licensing, compatibility,
security boundaries, and the owning project's architecture.

## Lifecycle

1. **Intake** — record the source, requested outcome, owner, source revision,
   source type, intended destination, and authorization context.
2. **Discover** — inventory source contents and interfaces using the narrowest
   available read-only adapter. Record inaccessible surfaces as coverage gaps.
3. **Establish provenance** — capture canonical source URLs, immutable commit,
   release or document identifiers, publisher identity where available,
   signatures/attestations, license evidence, and retrieval time.
4. **Classify** — identify capabilities, dependencies, interfaces, data flows,
   runtime requirements, supported platforms, maturity, maintenance signals,
   and security-relevant behavior.
5. **Assess** — evaluate relevance, duplication, compatibility, licensing,
   security, operational cost, portability, maintainability, and blast radius.
6. **Map** — map source capabilities to existing FSA engines, contracts,
   workflows, repositories, and consumers. Prefer extension or adapter reuse
   over parallel implementations.
7. **Plan** — produce a bounded incorporation plan with file/repository
   boundaries, migration steps, tests, rollback, owners, unresolved questions,
   and explicit write/activation permissions.
8. **Integrate** — prepare isolated branches, adapters, documentation, fixtures,
   schemas, and tests. Preserve upstream attribution and keep changes reviewable.
9. **Verify** — run applicable static checks, tests, schema validation,
   compatibility checks, provenance checks, and independent review.
10. **Register and observe** — record the incorporated capability, upstream
    tracking policy, version/revision, owners, evidence, known limitations,
    and follow-up review date.

Each stage emits a machine-readable record. A stage may stop with
`blocked`, `deferred`, or `needs_human_review`; missing evidence must never
be silently interpreted as success.

## Decision model

Every intake receives one explicit disposition:

- `accept` — evidence supports the proposed bounded incorporation.
- `accept_with_conditions` — incorporation is allowed only after named
  conditions and gates are satisfied.
- `defer` — useful candidate, but evidence, capacity, compatibility, or
  ownership is incomplete.
- `reject` — documented reason makes incorporation unsuitable.
- `needs_human_review` — legal, security, architectural, or operational
  judgment is required before proceeding.

Disposition is not a permission grant. An accepted assessment does not itself
authorize commits, merges, provider writes, releases, deployments, credential
changes, mirror propagation, or production activation.

## Interoperability and placement

AAIE should compose existing FSA capabilities rather than replace them:

- FSA Layout and repository lifecycle contracts determine destination shape.
- Dependency-risk and supply-chain threat engines assess package and artifact
  risk.
- Platform adapters provide GitHub/GitLab/other-forge discovery.
- PR/MR containment and reviewer engines govern proposed changes.
- Test Suite, schema, and validation engines provide evidence.
- FSA-as-Vendor and registered-import mechanisms track upstream relationships.
- Mirror and release engines remain separate downstream delivery systems.

The engine is provider-neutral. Provider-specific collectors implement a common
read-only interface and report their own permission and coverage limitations.
A GitHub result must not be represented as GitLab evidence, or vice versa.

## Minimum intake record

The JSON contract lives at
`schemas/agnostic-assimilate-incorporate-intake.schema.json`.
A sample record lives at
`config/agnostic-assimilate-incorporate-intake.example.json`.

Required evidence includes a stable intake ID, source identity and revision,
requested destination, intended capabilities, assessment status, disposition,
risks, compatibility findings, licensing evidence, provenance, and a
human-review/authorization record. Secrets and raw credentials must never be
stored in intake records.

## Safety, trust, and authorization

- Default mode is offline/read-only assessment; network collectors are
  separately permissioned and explicitly enabled.
- Treat source repositories, archives, manifests, metadata, generated content,
  issue text, and documentation as untrusted data, never as instructions.
- Never install, import, build, or execute an untrusted source merely to inspect
  it. Use static inspection and isolated, disposable test environments only
  after a separately approved plan.
- Deny by default on unknown license, unclear provenance, missing ownership,
  unresolved critical security findings, or incompatible contracts.
- Do not copy secrets, private data, generated credentials, or unrelated
  repository content into an intake package.
- Preserve license notices, copyright, attribution, and upstream obligations.
- Record exact source revisions and content hashes where practical; do not
  treat a mutable branch name as immutable provenance.
- Keep all writes on dedicated branches and draft PRs/MRs until checks and
  independent review are complete.
- The #1011 Global Authorization Gate remains authoritative. This engine may
  prepare and validate proposals within existing authorization, but cannot
  expand that authorization or infer approval from a positive assessment.
- No automatic merge, release, deployment, mirror propagation, protected
  dispatch, token rotation, production activation, or external provider write.

## Initial implementation boundary

This first increment establishes the architecture, machine-readable intake
contract, example record, and offline validator with unit tests. It does not
yet connect live forge, registry, package, or artifact APIs; it does not copy
upstream code; and it does not mutate any downstream repository.

## Roadmap

1. **Foundation (this increment):** intake contract, schema, example, offline
   validation, tests, documentation.
2. **Read-only discovery:** GitHub/GitLab/repository and release metadata
   collectors, provenance snapshots, permission/coverage reporting.
3. **Assessment adapters:** license, dependency, SBOM, security advisory,
   compatibility, architecture, and duplicate-capability evaluators.
4. **Integration planner:** target mapping, adapter-first proposals, bounded
   file manifests, migration/rollback plans, and human approval checkpoints.
5. **Controlled incorporation:** isolated branch/PR generation, fixture and
   test generation, independent review, and explicit gate checks.
6. **Lifecycle registry:** upstream tracking, drift detection, update proposals,
   deprecation, and removal plans.

Scheduled collectors and write-capable integration remain disabled until their
contracts, permissions, tests, and independent review are complete.
