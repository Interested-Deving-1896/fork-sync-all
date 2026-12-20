# FSA #1011 current-decision resolver (offline adapter contract)

## Authority and purpose

FSA #1011 remains the sole global grant/deny authority. The resolver does not
create decisions, interpret free-form comments as grants, or infer permission.
It accepts only a complete, authenticated, normalized snapshot containing an
explicit structured decision and signed receipt. The signed receipt is then
passed to the existing cryptographic verifier, which performs exact
operation/identity/policy binding and replay checks.

## Required source evidence

The versioned snapshot contract binds:

- canonical repository name and immutable repository ID;
- issue number 1011, open state, and issue update timestamp;
- observation time, current policy revision, latest comment ID, and explicit
  complete/pagination-complete flags;
- the current active decision-reference set;
- each decision comment's immutable comment ID, owner account ID/login,
  creation time, canonical comment URL, body digest, decision reference,
  policy revision, explicit authorized/denied state, and signed receipt.

The resolver verifies snapshot authenticity through an injected authenticator,
then rejects wrong repository/issue identity, closed issues, incomplete
pagination, stale/future snapshots, snapshots older than the issue update,
duplicate or ambiguous references, non-owner provenance, mismatched comment
URLs, body-digest errors, inactive decisions, policy drift, denied decisions,
and receipt-envelope/payload mismatches.

## Fail-closed behavior

The source, snapshot authenticator, clock, and current active-decision index
must be available and trustworthy. Any exception, stale or ambiguous evidence,
missing provenance, or incomplete snapshot denies resolution. The resolver
does not fall back to cached comments, caller assertions, fixture success, or
a previous decision. The downstream receipt verifier still validates the
signature and exact operation bindings; this resolver alone never authorizes a
writer.

## Limitations and production requirements

This is an offline contract with local fakes. It does not call GitHub, retrieve
issue comments, authenticate real API responses, verify GitHub actor identity,
or produce signed receipts. The injected snapshot authenticator is not
implemented here. The schema's canonical repository/owner IDs are explicit
for this FSA instance and must not be generalized to another authority.

A production adapter requires a separately reviewed authenticated source,
complete paginated read, independent provenance/integrity verification,
policy-revision and active-decision derivation, freshness/rollback protection,
and a signed receipt issuer/verifier with protected key custody. Live
authorization service access and activation remain separately gated by
operation-bound #1011 authorization. No live request or mutation is part of
this implementation.
