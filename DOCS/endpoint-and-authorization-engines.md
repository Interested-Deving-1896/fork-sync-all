# Endpoint and Explicit Authorization Engines

FSA carries consumer-owned implementations of two separate UAAPI contracts:

- **Endpoint Registry Engine** validates and normalizes endpoint descriptors.
- **Explicit Authorization and Security Controls Engine** evaluates access policies against identity assertions that have already been verified by a trusted authentication boundary.

## Separation of responsibilities

Endpoint metadata describes what an endpoint is, its method/path/version, lifecycle, exposure classification, and the policy reference required for access. Registration, discovery, or an `exposure: public` label never grants permission to invoke it.

Authorization is a separate decision. Policies use explicit allow/deny rules, exact subject/action/resource matching with deliberate `*` wildcards, required scopes and roles, optional MFA and approval requirements, and a deny-by-default baseline. Explicit deny rules override all allow rules.

## Current preview behavior

- Offline, deterministic descriptor validation and policy evaluation only.
- Active endpoint descriptors must require authentication and name an authorization policy.
- Endpoint paths reject query strings, fragments, percent-encoding, duplicate separators, traversal segments, and malformed path parameters.
- Unknown descriptor, identity, policy, and rule fields are rejected.
- Authorization consumes an already-verified identity assertion. It does not validate passwords, tokens, signatures, issuer/audience claims, or identity-provider responses.
- No HTTP middleware, route registration, route dispatch, token issuance, credential storage, network access, or privileged operation is enabled.

## Security boundary

The authorization evaluator is a reusable policy primitive, not a substitute for a complete authentication and enforcement layer. A production integration must verify issuer, audience, signature, expiry, revocation, and identity provenance at a trusted boundary; bind the verified principal to the request; enforce the decision before handler execution; prevent confused-deputy and cross-tenant access; and produce protected audit evidence. Deny on evaluator errors, unavailable policy, missing identity, or unknown operation.

No current FSA/UAAPI HTTP route is wired to this evaluator. Do not expose the API beyond its existing loopback-only boundary on the strength of these preview engines.