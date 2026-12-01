# API composition

UAAPI provides a provider-neutral, deterministic route-composition engine for
applications that need to combine independently owned API surfaces.

## Contract

- Registry schema: [api-registry.schema.json](../config/api-registry.schema.json)
- Example registry: [apis.example.yml](../config/apis.example.yml)
- Composer: [compose_apis.py](../scripts/compose_apis.py)
- API-only staging export: [API export contract](api-only-namespace-export.md) (separate from composition)

Each registry entry declares a stable API ID, owner, role, contract version,
enabled state, unique order, route manifest, adapter root, optional prefix and
capabilities. Composition is deterministic and rejects duplicate IDs/orders,
unsafe paths, missing manifests/adapters, unsupported methods and route
collisions. Disabled entries are not loaded.

## Plan-only usage

```bash
python scripts/compose_apis.py --registry config/apis.example.yml --repo-root .
python scripts/compose_apis.py --registry config/apis.example.yml --repo-root . --output /tmp/composed-routes.yml
```

The composer never imports or executes adapter scripts, starts a server,
dispatches workflows, accesses credentials or mutates provider resources.
It only validates metadata and emits a route manifest. Runtime integration
must separately enforce route-level authentication and backend semantics.

## Ownership model

UAAPI owns generic composition mechanics and schema. Consumer projects own
their route manifests, adapters, authorization policy, secrets, deployment
configuration and domain extensions. Consumers should pin UAAPI to an immutable
commit or release and declare the supported composition contract version.
Synchronization is review-based; this project does not overwrite consumer files.
