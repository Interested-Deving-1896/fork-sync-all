# FSA Multi-API Engine

The Multi-API Engine generalizes the existing UAA + FSA + optional consumer route merge into a declarative, ordered API composition contract.

## Model

- **UAAPI** is the provider-neutral foundation.
- **FSA-API** is the FSA-owned domain/control-plane API.
- **FSA_UAAPI-API** is the logical base bundle formed by composing UAAPI and FSA-API. It is a composition, not a third copy of either implementation.
- **BDFS-API** is a downstream domain extension. A BDFS consumer composes the FSA_UAAPI-API bundle with its own BDFS routes and adapters.

This allows other consumers to add their own API domains without changing FSA's base APIs.

## Registry contract

Each consumer owns an `apis.yml` registry with:
- schema version and explicit collision policy;
- stable API ID, owner, role, contract version and route manifest;
- enabled state, order, optional route prefix and declared capabilities.

The registry is declarative metadata. It does not grant permission to execute arbitrary scripts, access secrets, write to another repository, or perform host operations.

Example composition order:

1. `uaapi` — generic routes;
2. `fsa-api` — FSA-specific routes;
3. `bdfs-api` — BDFS-specific routes under `/api/bdfs`.

The engine rejects duplicate API IDs, duplicate order values, invalid paths, missing route manifests, unsafe script paths, unsupported methods and route collisions. Collision policy is fail-closed; there is no implicit override or last-writer-wins behavior.

## UAAPI consumer conformance

The current UAAPI and FSA composers have documented differences in output envelopes, method normalization, adapter path representation, contract-version validation, and root-route prefixing. See [UAAPI consumer conformance](UAAPI-CONSUMER-CONFORMANCE.md) for the exact comparison, semantic fixture, and acceptance gates.

That document is a compatibility baseline, not a claim that the two implementations are already interchangeable. The path-resolution difference is explicitly reserved for separate review.

## Validate and preview

From the repository root:

```bash
python3 fsa-api/multi-api/compose_routes.py \
  --registry fsa-api/multi-api/apis.example.yml \
  --repo-root . \
  --dry-run
```

To emit a merged route manifest:

```bash
python3 fsa-api/multi-api/compose_routes.py \
  --registry fsa-api/multi-api/apis.example.yml \
  --repo-root . \
  --output /tmp/composed-api-routes.yml
```

The command only reads manifests and writes the requested local output file. It does not start a server or invoke adapter scripts.

## Rollout boundary

This is the initial engine contract and offline composer. The existing `fsa-start.sh` runtime continues to use its current UAA + FSA + optional consumer merge until a separate integration change wires the validated registry into startup and its tests. Template propagation must remain opt-in and profile-scoped until that runtime integration is reviewed. Do not automatically propagate or activate downstream APIs as part of this contract PR.
