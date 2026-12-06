# Agnostic Fixture-Backed FSA Integration Engine

## Purpose

Provide a deterministic, offline conformance boundary between FSA's consumer adapter and UAAPI's canonical contracts. The first target is the Agnostic Contract Lifecycle in UAAPI #33 and FSA #1433.

## Ownership

- UAAPI owns canonical schemas, semantic validation and normalization.
- FSA owns the consumer adapter, fixture orchestration, scope binding and reporting.
- The Global Authorization Gate in #1011 remains the sole authorization authority.
- #1168 remains the engine registry; #1175 remains workflow-binding authority; #1237/#1248 remain evidence and operation-identity authorities.

The runner imports the validator from the exact pinned UAAPI checkout; it does not copy lifecycle rules into FSA. Fixtures are synthetic and cannot establish identity, acceptance, fulfillment, legal effect or authorization.

## Immutable upstream pin

The current integration manifest pins:

- Repository: `Interested-Deving-1896/unified-agnostic-api`
- Contract: `urn:uaapi:agnostic-contract-lifecycle:1.0.0`
- Commit: `a4421432acdfdd78437d3c5c862bf6f7229a46df`
- Schema: `contracts/agnostic-contract-lifecycle.schema.json`
- Schema SHA-256: `5c19fc10c26c4d41b2f44a5f057b49862115002ef618e64f1e4fc6334bf16bc7`

The commit is an immutable source revision, not a branch alias. The runner verifies the checkout HEAD, schema bytes and schema `$id` before importing the canonical validator. If the upstream PR changes, this consumer pin remains fixed until a separately reviewed update changes both revision and digest.

## Fixture corpus

The synthetic fixture set covers:

- A valid four-record lifecycle.
- Missing explicit acceptance from a required party.
- Fulfillment without verified obligation evidence.
- A party reference crossing the declared tenant scope.

Each fixture has a SHA-256 digest in the fixture manifest. The runner rejects malformed/duplicate fixture metadata, non-boolean expected outcomes, absolute or traversal paths, symlink escapes, missing files and digest mismatches. It reports only fixture validation outcomes; it does not contact providers or write state.

## Current state and safety

The integration is ready for offline fixture validation but remains disabled by default. No production registration or workflow binding is claimed.

- No network or credentials.
- No provider reads or writes.
- No external routes or workflow dispatch.
- No production activation, deployment or authorization bypass.
- A contract, fixture or validation result never grants authority.

All future privileged writers remain subject to a fresh decision by the existing Global Authorization Gate at the actual writer boundary.

## CI dependency

The FSA workflow allowlist is owned centrally by `scripts/validate-workflows.sh`; this integration does not create a parallel allowlist. Its parent FSA lifecycle branch adds the local/offline lifecycle workflow to that canonical allowlist. PR validation must use the updated parent branch so the repository-wide allowlist test sees the new workflow.

## Remaining work

1. Re-run the named automatic PR-event schema/config, focused contract/security tests and lint checks against the updated parent branch and exact PR head.
2. Resolve any CI or review findings and revalidate the upstream pin if UAAPI #33 changes.
3. Verify canonical registry and workflow-binding contracts before any future registration.
