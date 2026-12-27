# FSA Vendor Interoperability Architecture

**Status:** architecture baseline and audit; implementation is not yet enabled by this document.

## Purpose

FSA needs three distinct capabilities over one shared provider-neutral interoperability core:

| Engine | Direction | Responsibility |
|---|---|---|
| **FSA to Vendor** | FSA → external provider | Publish or export selected repositories, refs, metadata, releases, packages, and artifacts to a configured vendor/platform. |
| **Vendor to FSA** | external provider → FSA | Discover, import, and ingest approved repositories, refs, metadata, releases, packages, and upstream changes into FSA-managed systems. |
| **FSA as Vendor** | consumer ↔ FSA provider contract | Let downstream systems discover and consume FSA-managed repositories, artifacts, metadata, and services through stable, documented provider interfaces. |

These engines are not aliases for mirroring. Repository mirroring, upstream ingestion, artifact/package publication, OTA/template delivery, and an FSA-hosted provider/API are separate operation classes.

## FSA-API / FSA-AI and Harness integration

FSA-API is the transport/adapter surface; FSA-AI is the domain capability layer; FSA as Vendor publishes only allowlisted, versioned capabilities; and FSA as Harness consumes those capabilities through explicit workflow bindings. FSA Layout supplies identity, ownership, and path scope without granting permission.

See the [integration contract](fsa-api-ai-harness-contract.md) for the responsibility matrix, relationship constraints, API authentication blocker, AI safety boundary, catalog/binding envelope, and delivery gates. This does not activate API network exposure, model/tool execution, vendor publication, workflow dispatch, or consumer propagation.

## Existing capability map (initial audit)

| Existing component | Current role | Relationship to the proposed subsystem |
|---|---|---|
| scripts/import-repo.sh + import-repo.yml | Imports Git-compatible source repositories into the canonical FSA owner; can optionally register ongoing sync and mirror onward. | Vendor to FSA foundation; needs explicit trust, ownership, and import-policy metadata. |
| registered-imports.json + scripts/sync-registered-imports.sh | Tracks imported sources and re-syncs all branches/tags to the FSA counterpart. | Vendor to FSA adapter/transport; current schema is minimal and needs provenance, policy, checkpoint, and conflict fields. |
| scripts/mirror-orgs.sh + mirror workflows | Pushes configured FSA repositories outward through OSP/OOC and GitLab mirror chain. | FSA to Vendor; currently specialized around the mirror chain and must retain canonical-source authority. |
| git-platform-sync.yml | Configurable push/pull/both synchronization for GitHub, GitLab, Gitea, Forgejo, and Codeberg. | Closest existing provider-neutral git adapter; bidirectional mode needs explicit per-direction authority and conflict policies. |
| scripts/sync-registry-sources.sh | Syncs declared upstream dependencies and feature branches using a registry. | Vendor to FSA/upstream sync pattern; useful registry precedent, not a universal vendor contract. |
| sync-uaa-vendor.yml | Vendors the UAA source tree into FSA-owned paths. | A concrete Vendor to FSA source-vendoring workflow; should remain distinct from runtime API exposure. |
| mirror-releases.sh, mirror-artifacts.sh, GHCR/PyPI/RPM/Flatpak workflows | Replicates or publishes release and package artifacts. | FSA to Vendor artifact adapters; must carry signatures, checksums, licenses, SBOMs, and provenance where available. |
| OTA workflows and config/ota-registry.yml | Opt-in template/OTA updates to downstream forks. | A form of FSA-as-provider distribution, but not a general discovery or artifact API. |
| fsa-api/core/adapters/bdfs/import.sh | Imports a BDFS workspace/image into a local execution environment, with a dry-run option. | Local execution adapter; not itself a remote vendor integration. |
| fsa-api / UAA | Provides API and adapter infrastructure. | Potential FSA-as-Vendor control surface, but route-level authentication/authorization must be verified before network exposure. |
| check-vendor-agnostic.sh / vendor tree | Detects deployment-specific fallback values in vendored components. | Useful vendor hygiene guard; not a provider registry or sync policy engine. |

This map is a source-level inventory, not a claim that every workflow has been end-to-end validated.

## Shared core contract

The three engines should use a versioned, provider-neutral operation envelope. A future schema should include at least:

- schema_version, operation_id, idempotency_key, correlation_id
- direction: to_vendor, from_vendor, or serve_as_vendor
- provider_id, provider_type, provider_capabilities
- source and destination canonical identities, including platform, host, owner/group, repository, ref, and object identity
- authority and ownership_policy for each repository/ref/path/artifact/metadata class
- trust_level, provenance, source commit/object digest, and parent/ancestry information
- requested_action, planned_mutations, approval_requirement, and dry_run
- checkpoint, retry budget, timeout/resource bounds, and conflict strategy
- result, structured status, timestamps, and redacted audit metadata

The operation, provider-registry, and ownership-policy JSON Schemas now define the initial versioned contracts. The planner and configuration validator enforce the conservative offline subset; fixture tests are the executable contract. Conflict strategies are limited to reject and manual_review, and every operation must declare approval_required: true. The consumer-facing gateway remains design-only; see [Provider Gateway Contract](provider-gateway-contract.md) for its read-only route and security requirements.

## FSA Layout Engine binding

Every vendor operation must carry a layout_binding that identifies the canonical
FSA vendor (fsa.vendor.fork-sync-all), layout (fsa.repository), schema and
layout versions, a registered relationship class, an explicit component/path
scope, and a reference to relationship evidence. The current offline planner
checks the binding's structure and compatibility; it does not yet resolve the
evidence reference or prove that the scope is registered in the referenced
layout manifest. That registry-resolution step remains required before an
apply-capable integration. The binding is classification and provenance input
only; it is not an authorization grant and does not replace #1011, provider
registration, ownership policy, or consumer approval.

The conservative direction/authority compatibility matrix is:

| Layout relationship | Candidate directions | Required authority |
|---|---|---|
| fsa_managed | to_vendor, serve_as_vendor | fsa_canonical |
| fsa_mirrored | to_vendor, serve_as_vendor | fsa_canonical |
| fsa_imported | from_vendor, serve_as_vendor | external_provider |
| fsa_template_consumer | to_vendor, serve_as_vendor | fsa_canonical |

These are compatibility constraints, not permissions. The operation planner
rejects a direction or authority that contradicts the declared relationship.
A separate policy decision must still constrain each object/path, provider,
environment, capability, and mutation. In particular, template-consumer
operations must scope only explicitly FSA-owned template components; imported
content must retain upstream provenance and license restrictions; and mirror
relationships must preserve canonical source authority.

## Required invariants

1. **Canonical authority is explicit.** External vendor presence never makes that vendor authoritative for an FSA canonical repository.
2. **No implicit write-back.** Vendor-to-FSA mutations require a registered source, explicit scope, policy approval, and appropriate protected credentials.
3. **Loop prevention.** Use stable origin IDs, operation IDs, idempotency keys, content digests, and ancestry to prevent echo loops across mirror chains.
4. **Dry-run first.** New providers begin with read-only discovery and deterministic dry-run plans.
5. **Least privilege.** Credentials are referenced from protected provider configuration; never committed, printed, or copied into operation records.
6. **Provenance and integrity.** Preserve or verify signatures, checksums, licenses, SBOMs, attestations, and source identity; quarantine unverifiable artifacts when policy requires.
7. **Bounded execution.** Enforce endpoint allowlists, payload and resource limits, timeouts, rate limits, and redirect/SSRF protections.
8. **Auditable state.** Record actor, provider, direction, objects, policy decision, plan, checkpoint, and result without secrets.
9. **No unauthenticated service exposure.** FSA-as-Vendor network interfaces stay disabled or loopback-contained until route-level authentication and authorization are verified.
10. **No behavior change by stealth.** Existing mirror/import workflows remain unchanged until each migration has parity tests and a rollback plan.

## Proposed subsystem boundaries

- **Vendor Registry Engine:** provider identities, capabilities, endpoints, trust roots, credential references, and opt-in status.
- **Vendor Policy Engine:** source-of-truth, ownership, allowed directions, object scopes, approvals, and conflict rules.
- **Vendor Plan Engine:** read-only discovery, diff/preview, deterministic mutation plan, and dry-run reporting.
- **Vendor Transfer Engine:** shared bounded transport, retries, checkpoints, rate-limit handling, and integrity verification.
- **Vendor Provenance Engine:** origin graph, content identity, and verifiable provenance records.
- **Vendor Publication Engine:** allowlisted catalog generation, immutable snapshots, consumer compatibility, revocation, and publication evidence.

## Delivery sequence

1. Complete the relationship, provider, operation, ownership-policy, and evidence schemas.
2. Build fixture-backed validators and read-only planners.
3. Audit existing import, mirror, OTA, artifact, and UAA vendoring paths against the contracts.
4. Add provider adapters one at a time, beginning with read-only discovery and dry-run.
5. Migrate existing workflows only after parity tests, independent review, explicit authorization, and rollback plans.
6. Keep hosted API exposure and downstream consumer propagation as separate, later security-reviewed stages.

## Security and rollout

The existing FSA-API already binds to loopback by default and refuses non-loopback binds while route-level authentication is not verified across supported backends. Preserve this restriction. The API is not yet an approved public vendor gateway. First establish a read-only catalog and local conformance tests; then verify authentication, authorization, rate limits, SSRF controls, redaction, audit logging, and revocation before considering network exposure.

No new integration may silently grant write access, bypass #1011, or change existing mirror/import behavior. Every operation must have an explicit source of truth, direction, path scope, dry-run plan, approval requirement, and evidence record.
