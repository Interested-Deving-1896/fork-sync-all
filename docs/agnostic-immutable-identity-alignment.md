# Agnostic Immutable-Identity Alignment Engine

Status: **proposal / offline contract baseline**. This document does not register or activate an engine.

## Purpose

Provide a typed, provider-neutral envelope and deterministic reconciliation semantics across FSA, BDFS, KPort, UAAPI and the Agnostic Unified AI Agent Framework. This is an alignment layer, not a new identity authority.

## Existing FSA foundation

Compose with the Repository Identity Resolver tracked by issue #1390. Preserve provider-qualified immutable repository IDs, FSA node identity, mirror-chain position, fork/import lineage, aliases and rename history. Do not duplicate its provider lookup or replace its registry. The shared envelope adds cross-domain identity typing and evidence exchange.

The canonical FSA engine manifest and workflow-binding owners remain #1168 and #1175; authorization remains governed by #1011. Registration is intentionally deferred until the existing manifest and binding contracts are reviewed and the schema is accepted.

## Identity dimensions

- **Logical identity:** the entity as defined by its owning domain.
- **Native identity:** an immutable identifier issued by a provider or source authority.
- **Content identity:** a digest of a precisely stated byte/content subject.
- **Locator:** a mutable name, slug, path, URL, owner, branch, tag or coordinate.
- **Lineage:** an explicitly evidenced typed relationship between entities.

A digest is not proof of ownership or logical identity. A matching name, URL, path, version, description or content is not sufficient proof of equivalence. Never collapse provider IDs into a lossy global string.

## Contract

The schema at schemas/identity/identity-envelope.schema.json defines the initial JSON Schema 2020-12 envelope. It deliberately keeps authority, native identifiers, content digest, mutable locators, aliases, relationships, exact revision pins, evidence and status separate.

Adapters must declare which identifiers are authoritative and immutable; which values are observations or mutable locators; which digest subject is hashed and how it is canonicalized; which relationships are supported and their evidence source; and which cases remain unknown or unsupported.

## Deterministic reconciliation

The offline evaluator should produce a stable report ordered by identity domain, canonical ID, entity kind and reason code. It must not infer equivalence. Missing, ambiguous, stale, conflicting or unsupported evidence yields a non-success status and no mutation plan.

A dry-run plan may describe proposed mapping corrections, but may not apply them. Every result must carry source revisions, manifest digests, evidence references and stable reason codes.

## FSA adapter semantics

- Repository identity: consume #1390 results; retain provider-native repository IDs.
- Mirror/fork/import: represent each repository as a distinct native entity and connect it through typed lineage; do not merge identities.
- Rename: record old/new locators as time-bounded aliases against the same authoritative repository identity only when provider evidence proves continuity.
- Ownership/transfer: treat authority changes as explicit events requiring separate authorization; never infer continuity from a matching slug.
- Snapshot: bind reports to exact commit SHAs and manifest digests.

## Required fixtures and conformance

Cover stable IDs with changed names; reused names with different IDs; duplicate native IDs within one authority; cross-provider mirror chains; forks and imports; missing IDs; conflicting authorities; stale aliases; digest mismatch; broken lineage; unsupported entity kinds; and exact-revision drift.

Assert deterministic byte-for-byte output, preservation of native metadata, no implicit alias promotion, fail-closed ambiguity, and zero network/provider writes in offline tests.

## Safety boundary

Read-only/offline by default. No automatic rename, transfer, delete, create, overwrite, import, publishing, promotion, deployment or mirror propagation. No secrets, token operations, protected dispatch, production activation, merge or release. Any operational integration requires its own review and explicit authorization under #1011.

## Cross-project coordination

The project-specific adapter contracts are maintained in their canonical repositories and coordinated by FSA issue #1660. No adapter may introduce a second registry, dispatcher, scheduler or authorization gate.
