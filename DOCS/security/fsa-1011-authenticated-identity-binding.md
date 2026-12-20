# FSA #1011 authenticated identity binding (offline adapter contract)

## Ownership

FSA #1011 remains the sole authorization decision authority. This adapter
produces authenticated principal and tenant evidence for the existing trusted
receipt verifier; it does not authorize an operation or interpret caller
actor/tenant headers as identity.

## Contract

The versioned policy schema defines an issuer, audience, algorithm allowlist,
maximum token age, bounded clock skew, subject claim, and tenant claim. The
Python adapter composes three injected interfaces:

- a trusted token source that obtains a token from authenticated middleware or
  session context, not arbitrary identity headers;
- a JWT verifier that verifies the token signature against configured,
  currently trusted keys and returns the key ID, algorithm, and claims;
- a nonce/context verifier that binds token claims to server-held request or
  session context.

The adapter checks signature-verification status, non-empty key ID, allowed
algorithm, exact issuer, audience membership, subject, tenant, numeric exp/iat/
nbf claims, expiration, not-before, future-issued tokens, maximum token age,
nonce, and context binding. Any missing dependency, exception, mismatch, or
invalid clock fails closed.

Key rotation is delegated to the injected JWT verifier's configured key source:
it must use explicit key IDs, enforce algorithm/key-type binding, accept only
currently valid keys, and reject revoked or unknown keys. The offline tests
exercise key-ID and algorithm requirements with local fakes; they do not fetch
JWKS or validate a live identity provider.

## Security limits

This is an adapter contract with synthetic tests, not a complete OIDC provider
integration. It does not fetch discovery documents or JWKS, manage provider
keys, persist nonce state, authenticate a real browser/session, or establish
issuer trust. No bearer token or credential is stored in source control or
fixtures. A production token source, cryptographic JWT verifier, key-rotation
and revocation source, and nonce/context store require separate review,
configuration, and operation-bound authorization. Caller-supplied actor,
tenant, nonce, or context headers are not trusted identity evidence.

A successful identity binding is only an input to the FSA trusted receipt
verifier. It never grants mutation permission; a fresh, exact, operation-bound
#1011 decision and writer-boundary recheck remain mandatory.
