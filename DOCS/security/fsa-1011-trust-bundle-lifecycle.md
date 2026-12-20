# FSA #1011 trust-bundle and revocation lifecycle (offline contract)

## Ownership and boundary

FSA #1011 remains the sole grant/deny authority. This module is a metadata
validator and in-memory lifecycle model; it is not a policy evaluator,
authorization service, credential store, key custodian, or live trust-root
ingestion service. A well-formed bundle is not thereby authentic or trusted.

The implementation is part of the offline trust-infrastructure work authorized
by the #1011 development addendum. It makes no provider or identity-provider
requests and has no production activation path.

## Versioned contract

The schema file defines version 1.0.0 with bundle identity, issuer, monotonic
sequence, generation time, and validity window; Ed25519 public-key records
with immutable key IDs, exact 32-byte public-key material, validity windows,
and lifecycle state (active, retired, or revoked); and append-only revocation
records with key ID, timestamp, reason, and the bundle sequence in which
revocation was recorded.

The Python validator rejects unknown or missing fields, duplicate IDs,
unsupported algorithms, malformed key material, naive timestamps, invalid
windows, and inconsistent key/revocation state. It computes a deterministic
SHA-256 digest for comparison and audit references.

## Rotation and revocation rules

- Rotation introduces a new key ID; an existing key ID cannot be rebound to
  different public-key bytes or validity metadata.
- Active may remain active, become retired, or become revoked.
- Retired may remain retired or become revoked.
- Revoked is terminal; reactivation is denied.
- Existing key records and revocation records cannot be removed or rewritten.
- Bundle sequence must strictly increase. Same-sequence equivocation and
  rollback are denied. Reinstalling the exact same digest is idempotent.
- A key is usable only when its state is active and its own validity window and
  the containing bundle's freshness/validity checks both pass.

## Cache freshness

TrustBundleCache is an in-memory offline model with an explicit maximum age.
It rejects bundles generated in the future, bundles outside their validity
window, stale bundles, not-yet-valid bundles, and rollback attempts. It does
not persist state across process restarts and is not a distributed cache.

## Security limitations and required next work

This slice does not cryptographically authenticate the bundle, provision
trust roots, establish key custody, connect a revocation feed, obtain current
#1011 policy, or verify source provenance. The issuer field is descriptive
metadata, not proof of issuer identity. The digest detects byte-level changes
only when compared against an independently trusted digest; it is not a
signature.

Before any production use, a separately reviewed authenticator must bind the
bundle to a configured out-of-band trust root and verify its signature and
provenance. Production key provisioning/custody, authenticated current
revocation retrieval, freshness policy, rollback-resistant persistent storage,
monitoring, recovery, and deployment each require their own authorization and
verification. Missing, stale, conflicting, or unverifiable trust state must
deny. No fixture, local cache, or caller-provided assertion can grant
permission.

## Tests

The new tests use synthetic public-key metadata and offline fixtures. They
cover schema semantics, duplicate and malformed records, freshness,
idempotency, rotation, terminal revocation, immutable key identity, history
retention, rollback, and same-sequence equivocation.
