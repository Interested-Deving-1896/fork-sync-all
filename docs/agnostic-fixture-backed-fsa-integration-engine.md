# Agnostic Fixture-Backed FSA Integration Engine

## Purpose
Provide a deterministic, offline conformance boundary between FSA's consumer adapter and UAAPI's canonical contracts. The first target is the Agnostic Contract Lifecycle in UAAPI #33 and FSA #1433.

## Ownership
- UAAPI owns canonical schemas, semantic validation and normalization.
- FSA owns the consumer adapter, fixture orchestration, scope binding and reporting.
- The Global Authorization Gate in #1011 remains the sole authorization authority.
- #1168 remains the engine registry; #1175 remains workflow-binding authority; #1237/#1248 remain evidence and operation-identity authorities.

The runner imports the validator from the exact pinned UAAPI checkout; it does not copy lifecycle rules into FSA. Fixtures are synthetic and cannot establish identity, acceptance, fulfillment, legal effect or authorization.

## Current state
The runner and manifest contract are implemented, but the engine is deliberately blocked and disabled until the immutable UAAPI commit SHA and SHA-256 of the canonical schema can be recorded. A mutable branch name is not an acceptable source pin. The connector surface available during this implementation exposed the branch's schema and validator contents, but did not expose its feature-branch commit SHA; no revision or digest is fabricated.

Once pinned, the runner verifies the schema digest, imports the validator from that exact checkout, verifies fixture digests, invokes the canonical validator and compares results with expected outcomes. Missing or inconsistent pins fail closed.

## Safety
No network, credentials, provider reads/writes, external routes, workflow dispatch, deployment or production activation are performed. Configuration remains disabled. All future privileged writers remain subject to a fresh decision by the existing Global Authorization Gate at the actual writer boundary.

## Remaining work
1. Obtain the exact head commit SHA for UAAPI PR #33.
2. Compute SHA-256 over the canonical schema at that commit.
3. Add the fixture corpus and end-to-end consumer tests against the pinned validator.
4. Verify canonical registry and workflow-binding contracts before registration.
