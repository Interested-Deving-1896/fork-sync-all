# FSA trusted selection-evidence verifier contract

## Purpose and ownership

This offline verifier validates a signed, complete source-selection inventory before its result is adapted to the verified_selection input of PR #1489.

- #1352 owns selection-evidence trust requirements; #1326 owns enforcement and independent verification.
- #1462 verifies #1011 authorization receipts; it is not a source-inventory verifier.
- #1011 remains the sole authorization authority. Verified selection is policy evidence, never permission to mutate.
- #1240 owns mutation plans/lifecycle; #1168 owns the engine registry; #1175 owns workflow bindings.
- Existing trust-bundle/key lifecycle and replay-store owners must be injected. This module creates no trust registry, key store, provider adapter, journal, authorization evaluator or evidence database.

## Envelope

The envelope contains exactly payload and signature. The payload binds issuer and unique evidence ID; exact policy-bundle revision; provider, host, repository, fully qualified ref and immutable source SHA; exact selection query and scope; complete inventory and pagination flags plus a duplicate-free selected item set; audience and operation/correlation ID; UTC issue/expiry timestamps; and a SHA-256 digest of canonical payload content.

Signature metadata is restricted to Ed25519 with a key ID and signature value. The injected authenticate(issuer, key_id, canonical_payload, signature) callback must be backed by an independently configured and authenticated trust lifecycle. An envelope field, issuer string, digest, or self-asserted boolean is never proof of trust.

## Verification sequence

1. Reject unknown envelope/payload/signature fields and malformed identities.
2. Require exact expected policy/source/query/scope/item-set/audience/correlation bindings.
3. Require complete inventory and pagination; empty or duplicate selected-item sets are rejected.
4. Recompute canonical SHA-256 digest.
5. Authenticate the exact canonical payload using the injected trust verifier.
6. Enforce UTC issue time, expiry and maximum age.
7. Atomically claim issuer/evidence ID/audience in the injected replay store.
8. Return typed verification: verified evidence only after every check succeeds.

Stable failure codes are raised as ValueError; authenticator/replay infrastructure errors fail closed. No provider requests or writes occur. The verifier does not itself authenticate GitHub/GitLab API responses, prove that a collector actually enumerated all pages, or create signatures. Those guarantees depend on the separately reviewed collector, its authenticated provenance, and injected trust/replay implementations.

## Integration boundary

Only the returned typed result may be adapted to PR #1489's verified_selection input. Do not pass raw envelopes, caller-provided verification flags, locally self-hashed snapshots, or unverified vendor-evidence records as trusted selection evidence. The #1489 policy evaluator remains separate; a policy match remains separate from #1011 authorization.

No operational workflow binding, Full Pipeline membership, live collector, production trust root, production replay service, dispatch, writer enforcement, merge, or activation is implemented by this contract. These require their own review and acceptance under #1168/#1175/#1011/#1240/#1326.
