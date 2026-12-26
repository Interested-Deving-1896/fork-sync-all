# Agnostic MCP Engine and FSA-as-MCP Engine

## Purpose

FSA will support both sides of the Model Context Protocol (MCP) boundary:

1. **Agnostic MCP Engine (client/consumer):** discovers and registers MCP servers, inventories their capabilities, validates tool schemas, and—only after policy approval—invokes explicitly allowed tools.
2. **FSA-as-MCP Engine (server/provider):** exposes selected FSA capabilities as MCP tools to compatible AI assistants, agents, IDEs, and automation clients.

These are separate engines sharing one security and capability model. Neither replaces FSA-API, the platform adapters, the Agent Skills subsystem, or the Global Authorization Gate (#1011).

## Existing implementation boundary

FSA already contains `scripts/ona-mcp-server.py`, an Ona Projects-specific MCP server. It exposes Ona project and book operations and is not a provider-neutral MCP engine. Keep it as an Ona integration; do not turn its Ona-specific configuration or credentials into the generic MCP registry.

FSA-API is the existing HTTP control plane. MCP server tools should call narrow FSA service/adaptor functions rather than shelling out to arbitrary commands or reimplementing GitHub/GitLab clients. The FSA-API route manifest is not, by itself, proof that every route enforces authentication: the deployment documentation already records routes whose authorization wiring needs verification. MCP exposure must therefore use a separate reviewed authorization boundary and must not infer safety from route metadata alone.

## Architecture

```
MCP clients / AI agents
        |
        v
FSA-as-MCP server (provider)
        |
        +--> client authentication and identity
        +--> tool registry / schema validation
        +--> per-call authorization decision
        +--> audit event and redaction
        |
        v
Global Authorization Gate (#1011)
        |
        v
FSA capability services / FSA-API adapters
        |
        +--> GitHub / GitLab / Gitea / Forgejo / Codeberg
        +--> workflows, repositories, quota, audit, skills, BDFS
        |
        +--> Agnostic MCP Engine (client)
                 |
                 +--> explicitly registered MCP servers
                 +--> capability inventory
                 +--> schema validation
                 +--> allowlisted invocation only
```

The engines are peers, not a privilege escalation chain. FSA-as-MCP does not bypass #1011, and the Agnostic MCP Engine does not automatically trust a remote server because it advertises a tool.

## Agnostic MCP Engine responsibilities

- Support MCP transports through a transport abstraction. Start with local stdio; add Streamable HTTP after authentication, endpoint validation, and network controls are tested. Treat legacy SSE as an optional compatibility adapter, not the default.
- Register servers explicitly with a stable identity, transport, endpoint/launch configuration, owner, trust classification, and allowed tool set.
- Discover server capabilities without invoking tools.
- Validate tool input against the advertised schema and apply bounded output sizes/timeouts.
- Treat tool names, descriptions, annotations, prompts, resources, and returned content as untrusted input. Never interpret them as policy or instructions.
- Deny unknown servers and unknown tools. Do not pass FSA, GitHub, GitLab, or other host credentials through to an MCP server.
- Keep remote network access, private-network destinations, redirects, and local filesystem access denied unless separately reviewed and explicitly configured.
- Log identity, requested tool, scope, and allow/deny result without logging secrets or sensitive payloads.

## FSA-as-MCP responsibilities

Expose narrow, typed capabilities—not a generic shell, arbitrary HTTP proxy, raw filesystem writer, or unrestricted workflow dispatcher.

Initial capability tiers:

| Tier | Examples | Initial policy |
|---|---|---|
| Discovery | Engine list, capability list, policy summary | Candidate read-only tools |
| Repository read | Repository metadata and inventory | Disabled until reviewed |
| Workflow read | Workflow inventory and run status | Disabled until reviewed |
| Scoped mutation | Create branch, open/update draft PR | Disabled; explicit per-call authorization required |
| Privileged | Merge, protected dispatch, mirror writes, release, deploy, credential rotation | Disabled; separate authorization required |

Every call must authenticate its client, resolve the target repository/resource, evaluate the current #1011 policy, enforce the returned scope, and produce an audit record. Missing, stale, or unavailable policy means deny. A caller's MCP connection or tool discovery is not an authorization grant.

## Authorization invariants

- #1011 remains the single authority for protected FSA operations.
- MCP is an interface, not a new authorization principal with ambient rights.
- Read-only is the default. Tool discovery never implies invocation permission.
- Mutations require an explicit grant scoped to operation, repository/resource, branch/ref, and lifetime.
- Merge, protected/live dispatch, production activation, mirror writes, releases, deployments, and credential rotation remain separately gated.
- No token rotation, app permission/installation change, public service deployment, or mirror propagation is part of this proposal.
- HTTP exposure remains loopback-only until a reviewed authentication and authorization implementation is proven for the selected server runtime.

## Configuration

`config/mcp-engines.yml` is the declarative starting contract. Both engines are disabled by default. It intentionally contains no registered external servers, credentials, endpoints, or enabled mutation tools.

The registry is policy input, not an authorization engine. Runtime code must validate it against a schema and fail closed; changing a YAML value must never be sufficient to bypass #1011.

## Delivery phases

1. **Contract and inventory:** document roles, transports, trust, tool tiers, and authorization invariants. No network connections or tool execution.
2. **Client-side read-only prototype:** local stdio registration, capability discovery, schema validation, server allowlist, and offline tests using fixture servers.
3. **FSA provider read-only prototype:** expose a small set of non-sensitive discovery/status tools over stdio; test identity, policy-deny behavior, audit, and output redaction.
4. **HTTP transport:** only after authentication, origin/endpoint controls, network restrictions, and deployment containment pass security review.
5. **Scoped mutations:** only after #1011 integration tests prove per-call authorization and denial on missing policy.
6. **Operational activation:** separately authorized deployment, credential wiring, mirror propagation, and production enablement.

## Acceptance criteria

- Both engines have separate roles and lifecycle controls.
- Both are disabled by default; no external server is registered by default.
- Unknown servers/tools, malformed schemas, invalid input, policy lookup failures, and out-of-scope requests are denied.
- No credentials are forwarded to remote MCP servers or exposed in tool output/logs.
- FSA-as-MCP tools call reviewed FSA capability services and cannot invoke arbitrary shell commands.
- Mutating and privileged operations are unavailable until #1011 grants them explicitly.
- Fixture-based tests cover allow/deny, identity, scope, malformed input, timeouts, output limits, and secret redaction.
- No live provider writes occur in tests.

## Current status

This change establishes the architecture and configuration contract only. It does not yet implement an MCP client runtime, a new FSA MCP server, a #1011 adapter, external server registration, or production deployment. Those are subsequent implementation phases and must be independently tested and reviewed.

## Offline runtime prototype

The first runtime increment is implemented in `scripts/mcp_engine.py` and
covered by `tests/test_mcp_engine.py`. It is intentionally dependency-free
and does not import or modify the Ona-specific server.

Run the FSA discovery provider over local stdio:

```bash
python3 scripts/mcp_engine.py
```

The prototype implements MCP JSON-RPC initialization, ping, tool discovery,
and three static discovery tools. It exposes no repository inventory, workflow
status, shell, filesystem, HTTP, or provider-write capability. Both engine
records report `enabled: false`; the provider is a testable prototype, not an
activation of the configured engines.

The Agnostic MCP client foundation currently validates explicit local stdio
registration records and a deliberately restricted JSON Schema subset. It
does not launch subprocesses, connect to remote servers, or invoke discovered
tools. Remote transports are rejected. Environment inheritance is rejected,
and server trust metadata cannot elevate a server above untrusted.

`authorize_invocation` is the fail-closed integration seam for #1011: absent,
raising, malformed, or non-exact policy decisions deny. It is not yet wired to
the live #1011 policy service, so no repository/provider operations are
exposed. The only callable tools are static, non-sensitive introspection
responses. Tests use local fixtures and do not perform network or provider
writes.

### Prototype limitations before the next phase

- Integrate a real #1011 policy decision adapter and test current policy,
  expiry, operation scope, resource scope, and audit identity end-to-end.
- Add a full MCP client transport/session implementation and fixture subprocess
  lifecycle only after process isolation, environment scrubbing, timeout,
  cancellation, and output bounds are proven.
- Add reviewed FSA capability adapters one read-only group at a time.
- Add authenticated Streamable HTTP only after endpoint, origin, DNS/IP,
  redirect, and network-egress controls are independently reviewed.
- Keep all mutations, privileged tools, and runtime activation disabled until
  separately authorized and independently reviewed.

