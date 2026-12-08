# UAAPI route authorization integration (FSA #1448)

## Ownership

- FSA #1011 is the sole authorization decision authority.
- FSA owns decision/receipt semantics and the trusted verifier implementation.
- UAAPI owns HTTP caller authentication, exact request construction, and consumption of an opaque verifier result.
- UAAPI must not mint decisions, evaluate local policy, or treat a bearer token as permission.
- #1168 remains the sole engine registry; #962 owns lifecycle; #1237/#1248 own operation identity/evidence/verification; #1240 owns mutation execution/idempotency; #1326/#1352 own enforcement coverage.

## Request binding

UAAPI sends the request described by its canonical schema, `schemas/route-authorization-request.schema.json`. FSA must independently verify all of these fields against the current #1011 record and its authorization evidence. Actor and tenant values received from UAAPI are assertions, not trusted identity proof; the verifier must bind them to a trusted authenticated identity source:

- actor, tenant and exact scope;
- route and HTTP method;
- exact target, mutation class, and credential capability class (never a credential value);
- canonical SHA-256 digest of the normalized input;
- preconditions;
- expiry;
- one-time operation ID;
- opaque decision reference.

Any missing, stale, expired, revoked, replayed, mismatched, or unverifiable field is a denial. A route policy, fixture, local token, user-facing bearer credential, or verifier response alone is not an authorization source.

## Verifier result contract

The verifier returns the shape in `schemas/uaapi-route-authorization-verifier-result.schema.json`. It must independently confirm that the opaque decision reference resolves to a current #1011 decision with exact binding. The UAAPI consumer compares the returned decision reference, operation ID and input digest with the request. The result must include the policy revision and expiry used for verification.

The verifier must be local/in-process or a separately secured internal integration. Do not expose it as an unauthenticated endpoint, return credentials, or persist secrets. Do not fabricate receipts, signatures, grants, or approvals for fixtures.

## Current implementation status

This branch now includes an offline verifier core in scripts/fsa_trusted_verifier.py, the signed receipt envelope schema in schemas/uaapi-route-authorization-signed-decision.schema.json, and adversarial tests in tests/test_fsa_trusted_verifier.py.

The core exposes injected DecisionResolver, IdentityBinder, PolicyRevisionProvider, SignatureVerifier and ReplayStore interfaces. It validates exact request/receipt bindings, trusted identity evidence, key metadata, signature integrity, current policy revision, expiry and one-time operation identity. The included HMAC-SHA256 implementation and in-memory replay store are synthetic offline fixtures only.

A live #1011 receipt resolver/current-authority lookup, production asymmetric signature and trust-root configuration, key custody/rotation and revocation feed, authenticated identity-provider adapter, durable/distributed replay store, deployment and provider writer integration are not implemented or activated. UAAPI's mutation helper must continue to deny production writes unless a separately reviewed trusted verifier integration satisfies this contract. This branch performs no live provider operations, credential access, dispatch, deployment, merge, or downstream writes.
