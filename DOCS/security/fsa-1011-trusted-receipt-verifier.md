# Offline FSA #1011 trusted receipt verifier

## Ownership and trust boundary

FSA #1011 remains the only policy decision point. This module verifies a signed,
operation-bound receipt resolved by an injected `DecisionResolver`; it does not
create decisions, grant permissions, infer approval, or contact GitHub/GitLab.
The `IdentityBinder` must obtain principal and tenant evidence independently
from caller-controlled actor/tenant headers. Missing or mismatched identity
evidence is a denial.

## Implemented offline contract

- Versioned signed-receipt envelope schema: `schemas/uaapi-route-authorization-signed-decision.schema.json`.
- Exact request/receipt binding for authority issue, actor, tenant, scope, route,
  method, target, mutation class, credential class, canonical input digest,
  preconditions, expiry, operation ID and opaque decision reference.
- Signing-key identifier, algorithm, validity window and revocation metadata.
- Pluggable `SignatureVerifier`; the included HMAC-SHA256 implementation is
  explicitly a symmetric synthetic-fixture verifier, not a production
  public-key signature implementation or trust root.
- Pluggable `DecisionResolver`, `IdentityBinder` and `PolicyRevisionProvider`;
  no live resolver, identity-provider adapter or current-policy source is included.
- Atomic process-local replay fixture that rejects a second use of an operation
  ID and expires old entries. It is not durable, distributed or production-safe.
- Fail-closed behavior for malformed, expired, mismatched, unsupported,
  unknown-key, revoked-key, invalid-signature and replayed receipts.

## Deliberate limitations

This is an offline verifier core and conformance contract. It does not prove
that a receipt remains current in GitHub issue #1011; a future trusted resolver
must independently establish current authority state and policy revision.
The fixture key is synthetic and must never be reused. Production asymmetric
signature algorithms, trust-root provisioning, key rotation/custody, revocation
feeds, durable replay storage, distributed atomicity, authenticated identity
adapters, deployment and provider writer integration are not implemented or
activated. Until those adapters are separately reviewed and authorized, no
production writer may rely on this module to perform a mutation.

## Tests

Run `python -m unittest tests.test_fsa_trusted_verifier`. Tests use synthetic
keys, fake decision resolution and fake identity evidence only. A failed
verification must stop before any writer is invoked.
