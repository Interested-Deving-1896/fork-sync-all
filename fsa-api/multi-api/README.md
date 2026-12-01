# FSA Multi-API Engine

The Multi-API Engine composes independently owned API surfaces through the
provider-neutral composer maintained by UAAPI.

## Model

- **UAAPI** owns generic API composition: the versioned registry contract,
  deterministic route composer, validation rules and generic conformance tests.
- **FSA-API** owns FSA-specific routes, adapters, authorization policy,
  workflow integrations and deployment configuration.
- **FSA_UAAPI-API** is the logical composition of UAAPI + FSA-API, not a third
  duplicated implementation.
- **BDFS-API** is a separately owned, opt-in extension. BDFS owns its routes,
  adapters, namespace materialization and verification.
- **AAE** orchestrates FSA API workflows, authorization and evidence. The
  generic UAAPI composer does not grant execution authority.

## Registry and composer

The FSA registry is [apis.example.yml](apis.example.yml). Its schema and
composer implementation are consumed from the immutable UAAPI revision
recorded in [fsa-api/config/uaapi-pin.yml](../config/uaapi-pin.yml).

The compatibility entry point remains:

```bash
python3 fsa-api/multi-api/compose_routes.py \
  --registry fsa-api/multi-api/apis.example.yml \
  --repo-root . --dry-run
```

This validates the actual pinned UAAPI runtime route manifest plus FSA routes.
It rejects duplicate API IDs/orders, unsafe paths, missing route manifests or
adapters, invalid methods/auth metadata and route collisions. Disabled
extensions are not loaded.

## Ownership and synchronization

FSA consumes generic UAAPI runtime paths into both
`vendor/unified-agnostic-api/` and `fsa-api/uaa/`. The allowlist is
[config/uaapi-sync-ownership.json](../../config/uaapi-sync-ownership.json).
The sync workflow opens a reviewable PR; it does not commit to protected
branches, merge automatically, copy secrets/workflows or overwrite
FSA-owned files. Divergence outside the declared shared paths is preserved.


### Upstream contributions

When an FSA change is genuinely reusable and belongs in UAAPI, the manual
[upstream proposal workflow](../../.github/workflows/propose-uaapi-upstream.yml)
compares the FSA consumer copy with its immutable pin, checks for overlapping
upstream edits, and proposes only allowlisted shared paths in a UAAPI PR.
It is dry-run by default, rejects same-path conflicts, and never pushes to
protected branches or merges automatically. FSA-specific changes stay in FSA.

## Runtime boundary

The current FSA server continues to use its established UAA + FSA + optional
consumer route merge. The Multi-API composer is validated offline and is not
wired into production startup yet. Do not switch runtime routing until
feature-toggle filtering, route-level authorization and consumer behavior
are proven equivalent in dedicated integration tests.
