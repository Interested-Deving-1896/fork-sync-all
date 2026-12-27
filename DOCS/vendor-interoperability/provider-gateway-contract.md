# FSA Provider Gateway Contract (design baseline)

**Status:** contract specification only. This document does not enable an HTTP
listener, create routes, grant credentials, or claim that a provider gateway is
implemented. The existing UAA launcher remains loopback-only until route-level
authentication and authorization are verified for every supported backend.

## Purpose and boundary

The FSA Provider Gateway is the consumer-facing, read-only interface for
approved FSA resources. It is a façade over canonical FSA data, not a second
source of truth and not a write-back or synchronization authority.

Initial consumers may include BDFS, KPort, UAAPI, the Agnostic Unified AI Agent
Framework, Made-To-Last Infrastructure, LKFM, and explicitly approved external
consumers. Each consumer must be registered and scoped independently; naming a
consumer here grants no access.

## Versioning and resource model

The initial contract version is `v1`. Breaking changes require a new major
version. Additive optional fields may be introduced only with compatibility
tests. Responses must include:

- `api_version` and a stable resource `id`;
- canonical repository identity (platform, owner, repository, and immutable
  object/ref identity where applicable);
- declared capabilities and the scope to which each capability applies;
- source revision or immutable artifact digest when available;
- provenance and license metadata, with unknown values represented as unknown;
- observation/generated timestamps in timezone-aware RFC 3339 format;
- pagination/completeness metadata for collection responses.

The API must not expose secret references, credentials, private repository
metadata, or unapproved resources in response bodies, errors, links, or logs.

## Read-only endpoint contract

The following routes are proposed interfaces, not deployed endpoints:

| Method and route | Contract |
|---|---|
| `GET /v1/health` | Minimal service health and contract version; disclose no secrets or internal topology. |
| `GET /v1/capabilities` | Gateway capabilities, supported API versions, limits, and read-only status. |
| `GET /v1/catalog` | Paginated catalog of only resources visible to the authenticated consumer. |
| `GET /v1/repositories/{id}` | Repository metadata, canonical identity, visibility decision, and supported read capabilities. |
| `GET /v1/repositories/{id}/refs` | Paginated refs with immutable commit/object identifiers and completeness state. |
| `GET /v1/artifacts/{id}` | Artifact metadata, digest, size, media type, license, provenance, and retrieval policy. |
| `GET /v1/artifacts/{id}/content` | Bounded artifact retrieval after authorization and integrity metadata checks. |

No `POST`, `PUT`, `PATCH`, or `DELETE` operation is part of the initial
contract. No route may trigger repository creation, ref updates, imports,
exports, mirroring, release publication, or workflow dispatch.

## Authentication and authorization requirements

Before any non-loopback listener is considered:

1. Every backend must enforce authentication before route execution.
2. Every request must be authorized against a registered consumer identity,
   allowed resource scope, and requested capability.
3. Deny by default on missing, malformed, expired, revoked, or unverifiable
   credentials; do not fall back to anonymous access.
4. Apply the same authorization policy to catalog enumeration, direct object
   lookup, pagination, artifact content, range requests, and error paths.
5. Prevent object-ID guessing from revealing whether an unauthorized private
   resource exists; use consistent not-found/denied behavior where appropriate.
6. Bound request size, response size, concurrency, pagination, timeouts, and
   artifact streaming. Enforce host/path allowlists and SSRF-safe URL handling.
7. Redact bearer tokens, authorization headers, signed URLs, and secret-bearing
   query parameters from logs and evidence.
8. Keep the listener loopback-only until independent security review verifies
   all of the above for shell2http, CGI, and webhook backends.

A configured bearer-token variable alone is not evidence of route-level
authentication. Health and error routes are not exempt from the policy.

## Consumer registration and capability negotiation

A consumer registration must identify a stable consumer ID, owner/contact,
approved environments, allowed resource scopes, allowed read capabilities,
credential reference (never the credential value), expiry/revocation state,
and approval evidence. Registration is configuration only; it does not create
or distribute credentials.

Consumers must first read `/v1/capabilities`, compare the returned API version
and limits with their supported contract, and fail closed on unsupported major
versions or capabilities. A declared gateway capability is not proof that a
specific resource is accessible.

## Integrity, provenance, and completeness

- Artifact retrieval must be bounded and must provide a digest over the exact
  bytes delivered. Consumers must verify the digest after retrieval.
- Preserve source repository/ref/commit identity and upstream provenance where
  available; do not infer authenticity from digest equality alone.
- Mark incomplete pagination, stale metadata, unavailable provenance, and
  partial artifact transfer explicitly. Never represent a partial result as a
  complete catalog.
- Support conditional retrieval only when validators are bound to immutable
  object identity; never use timestamps as conflict-resolution authority.
- A consumer must be able to distinguish not-found, not-authorized,
  unsupported, rate-limited, stale, incomplete, and transient service errors.

## Required conformance and security tests

The implementation is not eligible for network exposure until fixture-backed
tests cover:

- authenticated and unauthenticated requests across every backend;
- consumer isolation and resource-scope enforcement for list and direct lookup;
- private/unapproved resource non-disclosure, including pagination and errors;
- unsupported API versions and capability negotiation;
- pagination completeness, stale observations, and provider partial failures;
- artifact size limits, interrupted/range downloads, and digest mismatch;
- revoked/expired credentials and authorization failures;
- rate limiting, timeouts, concurrency limits, and safe retry semantics;
- secret redaction in logs, reports, URLs, and error responses;
- proof that all initial routes are read-only and cannot invoke write workflows.

The tests must run without live provider writes and should use local fixtures or
mocked transport. A green unit suite does not replace independent security
review or a separately authorized deployment decision.

## Activation gates

The gateway remains design-only until all gates are independently evidenced:

1. Contract/schema validation and consumer conformance tests pass.
2. Route authentication and authorization are verified for every backend.
3. Threat-model review covers IDOR, SSRF, cache leakage, pagination leakage,
   artifact streaming, and credential handling.
4. Read-only provider data collection has separately reviewed scopes and
   completeness/freshness semantics.
5. Independent reviewers approve the implementation and evidence.
6. Any non-loopback activation receives explicit authorization under FSA #1011.

This specification authorizes no activation, provider mutation, credential
rotation, mirror propagation, merge, release, or deployment.
