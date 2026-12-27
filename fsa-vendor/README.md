# FSA Dedicated Vendor Directory

**Status:** proposed architecture boundary; read-only design and contract work only. No vendor service or publication workflow is enabled by this directory.

This directory is the dedicated, provider-neutral publication surface for **FSA as a Vendor**. It is not a second copy of the FSA repository and must never be populated by recursively copying the FSA control plane.

## Architecture

```text
fsa-vendor/
  README.md                  # vendor boundary and entry point
  catalog/                   # approved, versioned capability listings
  contracts/                 # consumer-facing schemas and conformance rules
  engine/
    README.md                # FSA Vendor Engine responsibilities
    layout/                  # FSA Layout Engine subsystem contract
  provenance/                # export attestations, origin and integrity records
  snapshots/                 # immutable audit snapshot manifests (not live repo copies)
```

The directories are introduced as architecture boundaries. Empty implementation surfaces must not be interpreted as enabled capabilities.

## Separation of responsibilities

- **FSA Vendor Engine** owns publication planning, catalog generation, versioning, consumer discovery, delivery policy, and publication evidence.
- **FSA Layout Engine**, nested as an internal subsystem at `engine/layout/`, owns canonical repository relationships, path ownership, delegation, mirror/import classification, and layout reconciliation. It remains the authoritative layout policy; the Vendor Engine consumes its decisions and does not redefine them.
- **FSA-API** is a separate transport/adapter component under fsa-api/. Vendor consumers may discover approved API contracts, but the catalog must not expose internal control-plane routes or imply that route metadata proves authentication.
- **FSA-AI** is a separate domain-capability component under the optional fsa-ai/ layout path. It owns provider-neutral agent/model/tool contracts, budget admission, evaluation, provenance, redaction, and sandbox policy. FSA-API may expose bounded interfaces to it; transport and AI policy remain separate.
- **FSA as Harness** is a consumer/integration profile of FSA as Vendor. It consumes approved, versioned capability records and binds them to local workflow entrypoints through the Agnostic Actions Workflow Binding Engine (#1755) and binding acceptance contract (#1175).
- **FSA control plane** remains outside this directory. Privileged workflows, organization maintenance, credentials, mirror orchestration, and internal operational scripts are not vendor payloads.
- **Vendor catalog/contracts** expose only explicitly approved capabilities and stable consumer-facing interfaces.

## Publication invariants

1. Default-deny: nothing is published merely because it exists in the FSA repository.
2. Allowlist by immutable object identity and versioned manifest; deny private/internal paths by default.
3. No credential, token, privileged dispatch, org-maintenance, or write-back exposure.
4. Read-only consumer access first; network service remains disabled or loopback-contained until independent authentication, authorization, SSRF, and data-scope review passes.
5. Preserve source commit, content digest, license, SBOM/signature/attestation references where available.
6. Consumer relationship is independent of vendor capability subscription. A repository may be a mirror, import, managed repo, or template consumer and separately consume approved FSA vendor capabilities.
7. Every publication is reproducible, attributable, revocable, and auditable.
8. A vendor capability subscription or FSA Layout relationship never grants workflow execution, repository writes, model/tool access, or authorization.
9. API and AI capabilities must be separately allowlisted, versioned, digest-pinned, and scoped; no raw secrets, provider credentials, privileged routes, arbitrary tools, or unrestricted repository content enter the catalog.


## Historical template-pollution audit

The fleet audit is a separate read-only workstream defined in [the remediation contract](../DOCS/template-pollution/relationship-remediation.md). Each historically affected repository requires three independently identified immutable states:

- pre-template baseline;
- post-first-template-run result;
- current live state at the audit cutoff.

The audit compares all three by path, blob identity/content digest, mode, rename lineage, and commit provenance. It must not infer missing snapshots from current content. Unavailable, shallow, rewritten, or ambiguous history is recorded as `unknown`, never as proof of ownership or permission to delete.

## Status

This directory establishes the intended boundary only. It does not activate publication, create a network API, modify consumers, or authorize writes. Implementation proceeds through schemas, fixtures, deterministic read-only validation, independent review, and only then separately authorized operations.


## FSA-API / FSA-AI / Harness contract

See [FSA-API, FSA-AI, Harness, Vendor, and Layout integration contract](../DOCS/vendor-interoperability/fsa-api-ai-harness-contract.md). It defines component ownership, Layout relationship constraints, capability and binding envelopes, the current API authentication blocker, and the staged offline-first delivery sequence.
