# FSA Vendor Engine

**Status:** design contract; not production-enabled.

The FSA Vendor Engine is the orchestrator for the dedicated `fsa-vendor/` publication boundary.

## Responsibilities

- Consume authoritative repository/path relationship and ownership decisions from the FSA Layout Engine.
- Build an explicit allowlisted export manifest; never infer publishability from repository presence.
- Generate a versioned catalog of approved repositories, refs, artifacts, metadata, and interfaces.
- Validate licenses, provenance, digests, signatures, SBOMs, and attestations where available.
- Enforce consumer identity, capability scope, read-only defaults, rate limits, and audit records.
- Produce deterministic dry-run plans and revocation records.
- Keep GitHub/GitLab transport, artifact transport, and future API serving behind separate adapters.

## Non-responsibilities

The Vendor Engine does not own FSA's privileged workflows, mirror-chain orchestration, organization administration, token lifecycle, import write-back, protected workflow dispatch, or canonical repository layout policy.

## Dependency contract

`engine/layout/` is an internal subsystem boundary. The Layout Engine returns a versioned decision containing canonical repository identity, relationship type, path ownership, delegation, source-of-truth, and policy disposition. The Vendor Engine may publish only objects explicitly marked exportable by policy. Vendor publication must not mutate Layout state.

## Execution stages

1. Validate policy and immutable source identity.
2. Resolve approved objects and provenance.
3. Produce a deterministic, read-only publication plan.
4. Verify consumer scope and artifact integrity.
5. Publish only after independent review and explicit authorization.
6. Record receipt, digest, version, and revocation metadata.

No stage in this design enables a live provider write or network service.
