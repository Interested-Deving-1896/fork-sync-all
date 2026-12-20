# Agnostic Agent/Tool Integrations Engine (AATIE)

Status: proposed architecture and contract baseline  
Canonical tracking: [FSA issue #1485](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1485)

## Purpose

AATIE is FSA's provider-neutral **integration adapter and qualification layer** for external AI agents, coding agents, agent harnesses, tool servers, APIs and execution-side tool providers.

It translates provider-specific interfaces into versioned FSA contracts, records provenance and capability evidence, and exposes only qualified adapters to their consumers.

AATIE does not own agent selection, delegation scheduling, MCP protocol serving, credentials, authorization, runner capacity, domain business logic or the canonical operation journal.

## Engine boundaries

| Capability | Canonical owner | AATIE relationship |
|---|---|---|
| Agent/model identity and fit | #1161 | Consume; do not duplicate |
| Harness capability declarations | #1171 | Consume verified capability evidence |
| Agent/tool delegation and chains | #1386 Chainloader | Supply qualified adapters |
| MCP lifecycle and protocol projection | #1257 | Integrate as one interface |
| Credentials and provider identity | #905 | Use opaque credential references |
| Authorization and mutation policy | #1011 | Require an independent decision per operation |
| Runner capacity and isolation | #1015 | Consume approved execution profiles |
| Loop detection | #1035 | Emit normalized events |
| Operation identity/evidence | #1237/#1248 | Reuse canonical contracts and journal |
| Context continuity | #1330 | Pass bounded context references |
| Engine/capability registration | #1168 | Register pending; promote only after qualification |
| Workflow bindings | #1175 | Bind only qualified capabilities |

**Important separation:** AATIE owns adapter integration and qualification. Chainloader owns agent delegation and tool-call coordination. MCP Engine owns MCP protocol lifecycle. The domain engine that owns a capability remains responsible for its business logic and mutation preconditions.

## Provider adapter lifecycle

```text
discover
  -> identify exact provider/interface/revision
  -> validate adapter manifest and schemas
  -> verify provenance and license/NOTICE
  -> run offline conformance suite
  -> test isolated read-only adapter
  -> review security and evidence
  -> register as pending in canonical manifest
  -> explicitly qualify and enable
  -> monitor health, compatibility and revocation
```

Discovery is not qualification. Installation is not authorization. A declared feature is not evidence that the feature works.

Suggested lifecycle states:

- `discovered`: candidate found; no trust implied.
- `declared`: manifest and claimed capabilities parsed.
- `tested`: conformance tests passed for a pinned revision.
- `qualified`: required security and compatibility evidence reviewed.
- `enabled`: explicitly allowed by canonical policy/manifest.
- `degraded`: health, quota, compatibility or evidence is no longer satisfactory.
- `revoked`: adapter is disabled and must not receive new work.
- `unsupported`: required interface or behavior is absent.

## Versioned adapter manifest

The following is an illustrative v1 shape, not yet a registered production schema:

```json
{
  "contract": "fsa.aatie.adapter/v1",
  "adapter_id": "provider.example.tool-api",
  "provider_id": "provider.example",
  "interface": "https",
  "adapter_version": "1.0.0",
  "implementation": {
    "repository": "https://example.invalid/adapter",
    "revision": "PINNED_COMMIT_SHA",
    "license": "SPDX_IDENTIFIER"
  },
  "capabilities": [
    {
      "capability_id": "fsa.example.read",
      "schema_version": "1.0.0",
      "operation_mode": "read",
      "supports_streaming": false,
      "supports_cancellation": false,
      "requires_runner": false
    }
  ],
  "credential_ref": "secret://provider/example",
  "qualification": {
    "state": "discovered",
    "evidence_refs": []
  }
}
```

Production schemas must reject unknown fields where appropriate, validate identifiers and version formats, require pinned implementation provenance, and prohibit inline credential values. The illustrative `example.invalid` repository and placeholder values are not real integrations.

## Normalized invocation contract

Every invocation should bind to:
- immutable operation ID and optional parent/child correlation IDs;
- adapter ID, provider ID, exact adapter revision and interface;
- canonical FSA capability ID and schema version;
- typed, bounded arguments validated before provider dispatch;
- opaque credential reference and independent #1011 authorization reference;
- target, scope, expiry, idempotency key and budget ceiling;
- timeout, cancellation and retry policy;
- redacted result classification and evidence references.

The adapter must not accept a prompt or tool result as an authorization grant. It may transport an approved typed operation; it cannot widen the approved scope.

## Normalized result and error classes

Adapters should map provider-specific outcomes into a stable vocabulary:

- `succeeded`: provider returned a structurally valid result; this is not yet independently verified.
- `unsupported`: required provider interface/capability is unavailable.
- `invalid_request`: schema or precondition validation failed.
- `unauthorized` / `forbidden`: authentication or authorization failed.
- `rate_limited`: provider quota/rate limit was reached.
- `timeout`: bounded operation deadline elapsed.
- `cancelled`: cancellation was acknowledged or locally enforced.
- `retryable_failure`: transient failure; retry only under the owning retry policy and idempotency contract.
- `permanent_failure`: non-retryable provider or adapter failure.
- `degraded`: adapter/provider health or qualification is no longer sufficient.

A provider response remains untrusted data. The owning FSA engine or independent verifier determines whether task postconditions are satisfied.

## Security requirements

- Use #905 for provider/agent identity and opaque credentials.
- Require #1011 authorization for each operation, scoped to the exact capability, target, arguments, expiry and policy.
- Never put secrets in prompts, arguments, context, logs, traces, evidence or error strings.
- Treat remote content, provider responses, tool output and agent output as untrusted data.
- Validate all inputs and outputs against versioned schemas and size limits.
- Enforce timeouts, rate limits, concurrency caps, bounded retries, idempotency and replay protection.
- Default to read-only profiles; route mutations through their owning FSA engine and its preconditions.
- Do not expose arbitrary shell, filesystem, browser, network or provider access.
- Use isolated, verified runner profiles when execution is required.
- Preserve provenance, revision pins, license/NOTICE and revocation evidence.

## Loop and evidence integration

AATIE emits normalized, secret-free operation events compatible with #1237/#1248 and #1035. At minimum, events carry operation/correlation IDs, adapter/provider/interface identity, capability and schema version, precomputed request/response fingerprints, progress/cursor markers, structured outcome, retry/idempotency state and evidence references.

AATIE must not create a parallel event journal or loop detector. #1035 consumes these events to detect repeated no-progress operations, agent-tool cycles, polling stalls and retry storms. #1330 carries bounded context references between agents; AATIE must not dump full context windows into provider requests by default.

## Initial implementation plan

1. Inventory existing adapters and reconcile canonical contracts/owners.
2. Define strict manifest, invocation, result/error and normalized event schemas.
3. Build deterministic offline fake adapters and conformance tests.
4. Add one reviewed read-only reference adapter with no production credentials.
5. Connect qualified adapters to Chainloader (#1386) and MCP Engine (#1257).
6. Demonstrate equivalent typed read-only operations across two providers.
7. Register pending capability records in #1168 and promote only after review.
8. Consider narrowly scoped mutations only after all #1011, #905, runner-isolation and owning-engine gates are satisfied.

## Non-goals

AATIE is not an unlimited agent swarm, model-selection engine, agent registry, delegation scheduler, MCP server, workflow scheduler, runner manager, credential broker, authorization authority, generic shell gateway or replacement for domain engines.

## Current implementation status

This document records the intended boundary and contract baseline. It does not claim that a production adapter, provider credential, live agent invocation, cross-provider conformance result or production authorization path exists. Those require separate implementation and exact-head evidence.
