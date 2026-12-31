# Agnostic Repository Rename Engine

**Status:** proposed contract / offline-planning foundation  
**Tracking:** FSA issue [#1624](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1624)  
**Shared identity contract:** [#1620](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1620)

## Purpose and ownership

The Repository Rename Engine coordinates a repository's canonical slug change without conflating a repository rename with an owner transfer, fork conversion, mirror migration, product rename, or source-code migration.

FSA owns lifecycle orchestration, identity verification, authorization/evidence and provider coordination. Provider adapters own provider-specific capability discovery and operations. Documentation migration is planned by the companion README & Documentation Migration Engine. Product-specific names and compatibility contracts remain owned by their projects.

## Identity model

A rename plan must bind all mutable coordinates to an immutable provider identity:

- provider and host;
- immutable repository ID (and node ID where available);
- current owner and repository name;
- proposed owner and repository name;
- web, HTTPS clone, SSH clone and API URLs;
- default branch and visibility;
- fork parent/source identity;
- canonical source and each mirror edge/direction;
- known integrations, webhooks, deploy keys, Actions/CI references and package registries;
- provider capabilities and redirect guarantees, with evidence timestamps.

A repository name alone is never a safe identity key. A destination that redirects to a different immutable ID is a conflict, not a successful lookup.

## Plan lifecycle

1. **Inventory:** read-only discovery of identity, references, relationships and provider capabilities.
2. **Preflight:** validate target availability, immutable ID continuity, permissions, protected refs, workflows, integrations, packages, links and mirror graph completeness.
3. **Plan:** emit a deterministic plan containing source revision, manifest version, intended operation, ordered steps, warnings, blockers and required approvals.
4. **Review:** produce a reviewable plan artifact and obtain independent review.
5. **Authorize:** separately authorize one exact operation against provider, immutable repository ID, old coordinates, new coordinates and an expiry/confirmation boundary.
6. **Apply:** re-resolve identity and availability immediately before each write; abort on drift or incomplete prerequisites.
7. **Verify:** confirm immutable identity continuity, provider redirects, clone/API access, default branch, protections, integrations, package references, docs links and mirror graph.
8. **Reconcile:** record any incomplete step as an explicit recovery state; never hide partial completion behind a generic retry.

Planning and inventory never perform provider writes. A dry-run is not an authorization.

## Operation boundaries

The following are distinct operation types and must not be silently bundled:

- repository slug rename within the same owner;
- repository owner/organization transfer;
- mirror endpoint rename or recreation;
- fork parent/source relationship changes;
- documentation/reference migration;
- package/container registry rename;
- branch or tag rewrite (not part of the normal rename engine).

A provider-native rename may preserve Git history and create web redirects, but that does not prove that clone URLs, badges, packages, Actions references, webhooks, submodules, deploy integrations or external consumers have been updated.

## Authorization and containment

FSA #1011 remains authoritative. The default mode is report-only. Any future apply path must require a separately approved, exact-scope authorization and must not infer permission from a general request to proceed with planning.

The engine must not perform owner transfers, repository deletion/recreation, branch/tag rewrites, force pushes, mirror propagation, releases, deployments, credential rotations or production activation as side effects.

Use provider adapter interfaces and existing FSA policy/dispatch boundaries. No adapter may bypass the global authorization gate or write-boundary checks.

## Failure and recovery

- Fail closed for missing immutable IDs, ambiguous redirects, unavailable targets, incomplete inventories, permission uncertainty or unexpected provider behavior.
- Make each step idempotent where the provider supports it, but do not automatically replay a non-idempotent operation after an uncertain response.
- Record request/response identifiers, timestamps, before/after identity snapshots and verification evidence without logging credentials.
- Cross-provider mirror operations require their own ordered plan and authorization. A source rename does not authorize mirror changes.

## Offline validation requirements

Fixtures must cover stable IDs across a rename, target collisions, redirected lookups to a different ID, missing permissions, forks, mirrors, unsupported provider capabilities, partial completion and retry ambiguity. Tests must prove that report/plan modes invoke no write adapter methods.

## CLI and workflow shape (proposed)

- `fsa repository-rename audit --manifest <path>`
- `fsa repository-rename plan --manifest <path> --format json`
- `fsa repository-rename validate-plan <plan.json>`

An apply command must not be enabled until exact authorization binding, provider adapter conformance, write-boundary tests and independent review are complete. PR-event CI validates schemas and fixtures only; it does not dispatch provider writes.
