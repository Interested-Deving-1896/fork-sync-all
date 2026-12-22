# Agnostic OpenDeer Engine

## Status

Design and offline-first integration contract. The engine is disabled by default.
This document does not claim that OpenDeer provides a supported public API, webhook,
SDK, or authenticated automation interface. Those capabilities must be verified
before an online adapter is implemented.

## Purpose

The Agnostic OpenDeer Engine connects FSA to OpenDeer's open-source project
discovery and curation ecosystem while keeping FSA's orchestration provider-neutral.

OpenDeer is treated as an external discovery/catalog and contribution-coordination
source, not as an execution runtime, identity provider, code-hosting authority, or
trusted reviewer by default.

Official references:

- https://github.com/OpenDeernet
- https://github.com/OpenDeernet/OpenDeernet
- https://opendeer.net/en/

The upstream OpenDeernet repository describes project discovery, plain-language
project introductions, publication on opendeer.net, and occasional hands-on
improvement pull requests. The website presents itself as a curated open-source
project directory. The integration must preserve this distinction.

## Responsibilities

### FSA core

FSA owns:

- provider-neutral project identity and source provenance;
- normalized project records and deduplication;
- import, refresh, reconcile, and export planning;
- policy evaluation and authorization;
- contribution and review state tracking;
- audit events, retry policy, rate-limit handling, and observability;
- explicit approval gates for any repository mutation.

### OpenDeer adapter

The OpenDeer adapter may, when supported interfaces are verified:

- discover public project listings and project detail pages;
- normalize project metadata and source repository URLs;
- record listing provenance and observation timestamps;
- detect listing changes and stale metadata;
- link a project to its canonical upstream repository;
- ingest publicly visible contribution references and outcomes;
- expose a dry-run report of possible catalog updates.

The adapter must not infer that a listing is an endorsement, security audit,
independent review, or guarantee of project quality.

### Git hosting adapters

GitHub, GitLab, and other supported forges remain separate adapters. OpenDeer
must not bypass the existing platform adapter or repository authorization layer.
A discovered GitHub URL is an identity reference, not a permission grant.

## Normalized project record

The canonical record should support:

- `schema_version`
- `source_provider` (initially `opendeer`)
- `source_record_id` (optional; only when supplied by a verified source)
- `source_url`
- `observed_at`
- `canonical_repository_url`
- `repository_host`
- `repository_owner`
- `repository_name`
- `display_name`
- `summary`
- `topics`
- `primary_language`
- `license` (nullable; never inferred)
- `upstream_updated_at` (nullable)
- `listing_status` (unknown, listed, unlisted, stale)
- `provenance` (source URL and extraction method)
- `confidence` (explicitly derived from field completeness, not quality)

Unknown values remain null or unknown. The engine must not fabricate repository
metadata, infer a license, or treat missing data as negative evidence.

## Contribution coordination record

Contribution tracking is separate from project discovery and supports:

- repository identity and hosting provider;
- contributor identity as reported by the forge;
- issue or pull-request URL and number;
- contribution source (invitation, external submission, or public observation);
- observed state and timestamps;
- review status and verified outcome;
- links to the relevant source evidence.

OpenDeer's PR Contributor activity may be recorded as an external contribution
event. It is not an FSA reviewer identity and cannot satisfy FSA's independent
review requirement merely by being listed on the OpenDeer website.

## Engine operations

The provider-neutral command contract is:

- `discover`: enumerate source records when a supported source is available;
- `inspect`: retrieve one record and its provenance;
- `normalize`: convert source data into the canonical record;
- `validate`: validate schema, URLs, identity, and provenance offline;
- `plan`: produce an immutable proposed change set;
- `diff`: compare observed and stored records;
- `reconcile`: refresh records only through an explicitly enabled adapter;
- `contributions`: list and normalize contribution events;
- `report`: emit inventory, drift, and contribution summaries.

All operations that can change remote state must be separate from discovery,
inspection, validation, and planning.

## Safety and trust boundaries

1. Default mode is disabled/read-only.
2. Fixture-based tests and offline planning must work without credentials or
   network access.
3. Treat all remote descriptions, URLs, repository metadata, and contribution
   references as untrusted input.
4. Validate URL schemes and hosts; reject embedded credentials and unsafe
   redirects. Do not fetch arbitrary URLs supplied by untrusted project metadata.
5. Do not execute code, install packages, clone-and-run projects, or invoke
   project-provided workflows as part of discovery.
6. Do not send credentials, private repository data, or internal FSA metadata to
   OpenDeer.
7. Never create issues, pull requests, comments, invitations, listings, or
   repository changes through this integration without a separate authorized
   operation and an auditable plan.
8. An OpenDeer listing, like, project summary, or contribution record is not an
   independent human review, a security attestation, or approval to merge.
9. Preserve FSA's independent-review requirement. A contributor must not approve
   their own work; an OpenDeer account or automated agent is not presumed to be
   independent.
10. Fail closed when source interfaces, identity mappings, pagination, freshness,
    or provenance cannot be verified.

## Integration phases

### Phase 0 — contract and fixtures

- Document the provider boundary and normalized record.
- Add representative sanitized fixtures for project listing, detail, missing
  metadata, malformed URLs, stale records, and contribution events.
- Add offline schema and validation tests.
- No network access or credentials.

### Phase 1 — read-only source verification

- Verify whether OpenDeer publishes a stable API, feed, export, or documented
  page contract.
- Prefer a documented machine-readable interface over scraping.
- If only HTML is available, keep any parser explicitly experimental, bounded,
  and fixture-tested; do not assume page markup is a stable API.
- Record source terms, rate limits, attribution requirements, and cache guidance.

### Phase 2 — read-only adapter

- Implement bounded discovery and detail retrieval using only the verified
  interface.
- Add pagination, timeout, retry, cache, and rate-limit controls.
- Keep credentials out of the adapter unless a documented authenticated feature
  is proven necessary.

### Phase 3 — FSA catalog integration

- Integrate with FSA's existing project identity and platform-adapter contracts.
- Provide dry-run import, deduplication, drift, and provenance reports.
- Require explicit configuration before scheduled refreshes.

### Phase 4 — contribution coordination

- Track public contribution references and outcomes.
- Keep external contribution events distinct from FSA-created PRs and reviews.
- Require existing FSA authorization, CI containment, and independent review
  before any FSA repository mutation.

## Acceptance criteria

- Offline validation succeeds with no network or secrets.
- Invalid, incomplete, and hostile fixture data fails closed.
- Conflicting duplicate repository identities fail closed for explicit reconciliation.
- Every imported field retains source provenance.
- Unknown values remain unknown.
- No discovery operation can write to a remote service.
- No OpenDeer activity can bypass FSA reviewer, PR-event, or merge gates.
- A live adapter is not enabled until its source interface and usage conditions
  have been verified.

## Authorization boundary

This branch documents and prepares an offline-first integration. It does not
authorize merging, default-branch changes, production activation, credential
creation or rotation, remote OpenDeer writes, repository invitations, comments,
PR creation, merge operations, mirror propagation, releases, or deployments.
Those operations require their own explicit authorization and applicable
independent review.
