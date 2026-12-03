# Appwrite Engine — initial offline contract

**Status:** initial implementation slice; not a live Appwrite adapter.

The first Appwrite Engine increment validates a redacted provider configuration and
declared capability profile. It intentionally does not contact Appwrite, load
credentials, invoke MCP, deploy Appwrite, or mutate any Appwrite resource.

## Upstream and supported surfaces

The integration targets the official [Appwrite repository](https://github.com/appwrite/appwrite)
and its documented APIs. Appwrite exposes Auth, Databases, Storage, Functions,
Sites, Messaging, Realtime, Firewall/network controls, and MCP. These are separate
capability surfaces, not one all-or-nothing feature flag.

Cloud and self-hosted Appwrite are distinct targets. The validator requires HTTPS
for remote endpoints. HTTP is accepted only for loopback self-hosted development
addresses. This is a configuration-safety rule, not a claim that every Appwrite
deployment supports the same feature set.

## Configuration contract

A minimal local fixture:

```json
{
  "schema_version": "1.0",
  "provider": "appwrite",
  "instance": {
    "target": "self_hosted",
    "endpoint": "http://127.0.0.1:8080/v1",
    "project_id": "fixture-project",
    "server_version": "2.7.2"
  },
  "auth": {
    "mode": "api_key",
    "credential_ref": "env:APPWRITE_API_KEY",
    "scopes": ["projects.read", "databases.read"]
  },
  "capabilities": {
    "auth": "unknown",
    "databases": "unknown",
    "storage": "unknown",
    "functions": "unknown",
    "sites": "unknown",
    "messaging": "unknown",
    "realtime": "unknown",
    "firewall": "unknown",
    "mcp": "unknown"
  },
  "execution": {
    "network_accessed": false,
    "mutation_enabled": false
  }
}
```

Use `schema/appwrite-engine-config.schema.json` for the JSON Schema contract.
The validator also rejects secret-like literal fields. Store only references such
as `env:APPWRITE_API_KEY` or `secret:APPWRITE_API_KEY`; do not put key values in
configuration, fixtures, command lines, logs, reports, or commits.

Capability values are `supported`, `unsupported`, `unknown`, or `unavailable`.
At this stage they are declarations supplied by the caller. They are not verified
provider observations and must not be used as proof that an operation is available.

## Run locally

```sh
python3 scripts/appwrite_engine.py appwrite-config.json
python3 scripts/appwrite_engine.py appwrite-config.json --output appwrite-validation.json
```

Exit codes: 0 valid, 1 invalid configuration, 2 input/JSON read failure.

## Safety boundary

The report always states `read_only=true`, `network_accessed=false`,
`mutation_enabled=false`, and `execution_performed=false`. The input must
declare network and mutation disabled. No endpoint request is made, and no
credential reference is resolved.

Future live read-only collection must be a separately reviewed adapter with
endpoint allowlisting, TLS verification, bounded timeouts/pagination, rate-limit
handling, freshness/completeness evidence, and secret redaction. Any writes,
including project/service configuration, schemas, storage buckets, functions,
Sites, messaging, user/session changes, deployment, upgrades, migrations,
backups/restores, or network/firewall changes, must be separately scoped and
authorized through FSA's existing Global Authorization Gate and operation
lifecycle. A plan or declared capability is not authorization or execution proof.
