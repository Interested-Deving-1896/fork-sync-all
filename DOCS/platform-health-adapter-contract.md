# Platform Health Adapter Contract

## Purpose

Define the boundary between external platform-health sources and the offline
policy evaluator in `scripts/platform-health-engine.py`. An adapter collects
or imports evidence; it does not decide whether FSA may perform an operation.

This contract is intentionally read-only. Implementing it does not enable
polling, scheduling, provider writes, workflow dispatches, or enforcement.

## Adapter responsibilities

Each adapter MUST:

1. Identify itself with one registered source identifier:
   - `github-status`
   - `gitlab-status`
   - `statusgator`
   - `downdetector`
2. Return normalized observations matching
   `schemas/platform-health-snapshot.schema.json`.
3. Preserve the source's observation timestamp and timezone. Do not substitute
   collection time for source time; collection time may be recorded separately
   in adapter diagnostics.
4. Preserve provider, component, and region identity where supplied. Do not
   invent a region or infer a provider incident from an unrelated signal.
5. Include a source reference or stable incident/component identifier when
   available, without embedding credentials or sensitive response headers.
6. Classify transport errors, authentication/permission failures, quota limits,
   malformed payloads, and source-reported unknown status separately from
   `operational`.
7. Apply bounded request timeouts, bounded retries with jitter, and a per-source
   request budget. Retry exhaustion must produce an unavailable/unknown
   observation, not a healthy result.
8. Be deterministic under recorded fixtures and testable without network access.

## Authority and policy

- GitHub Status and GitLab Status are the only authoritative source class for
  provider policy mode.
- StatusGator is secondary evidence only.
- Downdetector is crowd-report evidence only. Regional reports must remain
  regional and must never be promoted into a provider-wide official outage.
- Secondary or crowd evidence may increase diagnostic visibility but MUST NOT
  independently change the policy mode produced by the evaluator.
- Missing, stale, malformed, or unavailable official evidence remains unknown
  and fails closed for non-urgent provider writes.
- No adapter or health result can authorize merges, releases, deployments,
  token changes, protected dispatches, mirror propagation, or other high-impact
  operations.

## Source-specific requirements

### Official GitHub and GitLab status

Use documented, supported status endpoints or feeds. Map source component and
incident states through explicit, versioned mappings. Unknown or newly added
upstream states must map to `unknown` until reviewed; never default them to
`operational`.

### StatusGator

Use only a documented and permitted integration method. Record the monitored
service identity and any aggregation delay. Treat its status as corroborating
evidence, not as a replacement for the provider's official status.

### Downdetector / downdetector-mcp

Treat `downdetector-mcp` as an external, independently maintained integration,
not as a trusted authority. Before adopting or executing it, review its license,
terms, data provenance, dependencies, permissions, network behavior, and
maintenance status. Pin any adopted dependency to an immutable revision and
review its code and transitive dependencies.

Use only an authorized, documented access method. Do not scrape pages, bypass
access controls, or assume that repository availability grants permission to
reuse service data. Preserve regional scope and label these observations as
crowd-sourced evidence.

## Snapshot and error semantics

An adapter batch should include a schema version and observations. A failed
source fetch must not be silently omitted if doing so could be mistaken for a
complete healthy snapshot; expose source availability and collection errors
in adapter diagnostics or a future envelope version. Do not overload the
existing observation status vocabulary to represent transport or quota errors.

The current version-1 evaluator accepts normalized observations only and
does not validate network provenance. The adapter layer must therefore validate
source payloads before normalization and must never accept untrusted source
content as executable instructions.

### Initial `downdetector-mcp` repository inspection

The reviewed repository currently declares an MIT license for its own source
code and identifies version 1.0.1 in `package.json`. The MIT grant applies
to that repository's code subject to its notice requirements; it does not by
itself grant rights to Downdetector's service, website, datasets, or the
separate `downdetector-api` dependency.

The inspected MCP implementation is a thin stdio wrapper around the
`downdetector-api` package. Its handler returns human-readable text rather
than a stable machine-readable observation. It formats report timestamps with
locale-dependent `toLocaleString()`, and an empty response is described as
possibly caused by Cloudflare rate limiting. The README also warns that the
public interface may be rate-limited and intermittently unavailable.

Consequently, this MCP server is useful as an integration reference, but is
not yet a drop-in production adapter. Before reuse, independently inspect and
pin the exact upstream revision and transitive package versions; review the
`downdetector-api` package's license, source, network behavior, and terms
compatibility; and replace text parsing with a typed, timestamp-preserving
adapter over an authorized interface. A returned error or empty response
must be classified as unavailable/unknown, never as operational.

## Operational safeguards for a future collector

Before any read-only collector is enabled, require:

- an explicit source allowlist and documented endpoint list;
- request and concurrency budgets, bounded retries, and circuit breakers;
- cache/TTL rules and stale-data behavior;
- structured, redacted diagnostics with no tokens or secrets;
- fixture-based parser tests, malformed-input tests, and upstream-state
  compatibility tests;
- dependency and license review for every third-party adapter;
- a dry-run report proving that collection cannot invoke provider mutations.

A collector may be considered for read-only rollout only after these controls
are independently reviewed. Any enforcement or provider-write integration
requires a separate authorization and a separate safety review.
