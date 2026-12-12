# Endpoint and Explicit Authorization Engines

FSA carries consumer-owned implementations of two separate UAAPI contracts:

- **Endpoint Registry Engine** validates and normalizes endpoint descriptors.
- **Explicit Authorization and Security Controls Engine** evaluates access policies against identity assertions already verified by a trusted authentication boundary.

Endpoint metadata describes method, local path template, version, lifecycle, exposure classification, and the authorization-policy reference. Registration, discovery, or an exposure label never grants invocation permission.

Authorization policies are deny-by-default. They support explicit allow/deny rules, exact subject/action/resource matching with deliberate `*` wildcards, required scopes and roles, optional MFA and approval requirements, and explicit-deny precedence.

## Preview boundaries

- Offline, deterministic validation/evaluation only.
- Active endpoint descriptors must require authentication and name a policy reference.
- Paths reject query strings, fragments, percent-encoding, duplicate separators, traversal segments, and malformed path parameters.
- Unknown descriptor, identity, policy, and rule fields are rejected.
- Authorization consumes an already-verified identity assertion; it does not authenticate credentials or validate token signatures, issuer, audience, expiry, revocation, or provider provenance.
- No HTTP middleware, route registration, route dispatch, token issuance, credential storage, network access, or privileged operation is enabled.

Production use requires a trusted authentication boundary, request-to-principal binding, enforcement before handler execution, cross-tenant isolation, policy availability checks, and protected audit evidence. All failures must deny. These preview engines are not a complete production authorization system.