# Agnostic Addenda Engine

This capability is implemented as an extension of the existing Addendum & Amendments Engine in PR #1435, not as a second registry or history store.

## Addenda lifecycle

An addendum is supplemental content attached to an exact source identity, revision and original-content SHA-256. It does not silently replace source content. Amendments remain a distinct proposal type.

The existing proposal/transition API retains append-only history and separates domain approval/adoption from authorization. The new `preview_adopted_addenda` function creates a deterministic read-only assembled view from caller-supplied records in their supplied order.

## Assembly guarantees

- Source content must match the supplied SHA-256 digest.
- Every record must be an adopted addendum for the exact source identity/revision/digest.
- Proposal text must match its recorded SHA-256.
- Duplicate IDs, unadopted records, amendments, cross-source records and stale/tampered content fail closed.
- Output includes applied IDs and a result digest.
- The source and input records are not mutated; no persistence or provider writes occur.

Conflict and completeness claims remain bounded to records supplied by the caller. The engine does not claim that the supplied history is complete.

## Authority boundaries

#1011 remains the sole authorization authority. Adoption is domain state, not permission to mutate a source. Any eventual source/provider mutation must use the canonical #1240 path and obtain a fresh #1011 decision at the actual writer boundary. #1168 remains the sole engine registry; #1237/#1248 retain evidence and operation identity ownership; #962 retains lifecycle ownership.
