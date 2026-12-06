# FSA Agnostic Contract Lifecycle Integration

This integration consumes the canonical UAAPI Agnostic Contract Lifecycle schema version `1.0.0`. UAAPI owns provider-neutral schema semantics and validation; FSA owns orchestration, configured adapters, scope, credentials, authorization, provider mutations and audit/workflow integration.

## Four capabilities

- **Agnostic Contracts Engine:** resolve and validate contract specifications and immutable revisions.
- **Agnostic Contracting Engine:** coordinate proposals/reviews and collect explicit party decisions.
- **Agnostic Contracted Engine:** observe accepted agreements, obligation state, lifecycle events, exceptions and evidence.
- **Agnostic Contractor Engine:** resolve scoped party references and track declared capabilities, assignments and evidence-backed qualifications.

These capabilities reuse the canonical FSA engine manifest, identity/source inventory, evidence/provenance infrastructure, workflow registry and existing authorization gate. They do not create another registry, identity provider, contractor directory, credential broker, scheduler, policy authority or evidence store.

## Current state

Contract-only, disabled by default. Offline inspect/validate/plan/status against fixtures only. No route, provider read/write, live negotiation, acceptance, signing, assignment, notification, payment, credential operation, workflow dispatch, build or deployment is enabled.

## Non-negotiable boundaries

A contract is not an authorization grant. Contractor identity and capability declarations are untrusted until independently verified. No operation may elevate privileges or bypass provider permissions, tenant scope or the existing Global Authorization Gate. No legal enforceability, signature validity, identity verification or compliance claim may be made without appropriate evidence and review.

FSA consumes the pinned UAAPI schema and semantic results; it must not fork or duplicate UAAPI domain validation. Future write paths must use the existing authorization and audit infrastructure.

## End-to-end acceptance path

Offline fixtures should demonstrate contract definition/version -> proposal -> explicit acceptance decisions -> contracted obligation tracking -> contractor assignment/evidence reference -> conformance result. Negative cases must include cross-scope IDs, forged/self-granted authority, missing acceptor, stale revision, replay, invalid transitions and fulfillment without verified evidence.
