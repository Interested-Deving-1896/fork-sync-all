# Agnostic provider verification and mirror parity

**Status:** offline-first implementation candidate for FSA #1574. No live provider
collectors, mirror writers, workflow bindings, or engine registration are included.

## Ownership

- **#985** remains canonical for mirror-chain topology, membership, inventory,
  pagination, and continuous audit. This capability consumes captured per-edge
  snapshots and policy; it creates no second chain registry.
- **#1168** remains the sole engine-registration authority. No registration is
  proposed here; **#1175** remains the workflow-binding authority.
- The existing scripts/vendor_evidence.py remains the shared operation/evidence
  foundation. This module is limited to provider identity, verification lifecycle,
  and policy-scoped ref parity.

## Provider identity

Identity is provider + normalized HTTPS host + namespace kind/stable namespace
ID + stable repository/project ID. Paths and canonical URLs are retained for
rename/transfer diagnostics; names alone never establish identity. A stable
identity key resolving to multiple canonical URLs is ambiguous. Credential-
bearing host/URL components and secret-like input fields are rejected.

## Verification lifecycle

verifying, verified, partial, stale, blocked, failed, and unknown are lifecycle
states, not separate engines. verified requires the captured observation identity to exactly match the request
identity, every mandatory check evidence reference to appear in the observation's
captured evidence set, all declared checks to pass, granted permissions, confirmed mapping, fresh timestamps,
complete namespace coverage, and complete pagination. Future-dated observations are
unknown rather than fresh. Missing checks remain
verifying; incomplete coverage is partial; stale evidence is stale; denied or
unknown permissions are blocked; a confirmed failed check is failed; ambiguous
identity or malformed evidence is unknown.

The evaluator consumes captured JSON only. GitHub and GitLab fixtures are
synthetic test data, not observations of live accounts or repositories.

## Mirror parity

The parity evaluator compares exact ref values selected by an explicit edge
policy. Tags are compared only when `compare_tags` is the boolean `true`; if the
field is supplied with any non-boolean value, the policy is rejected rather than
silently disabling tag comparison. Incomplete source
or target inventory and missing required refs yield partial; a complete inventory
with different values yields mismatch; only a complete match yields parity.
Observed ref and tag values must be full 40- or 64-character Git object IDs;
short or malformed values are rejected instead of compared.
Both source and target snapshots must also carry full immutable 40- or 64-character
Git object IDs; missing or abbreviated snapshot revisions force a partial result.
Findings include revisions, revision-validity flags, coverage, mismatches, and a
deterministic SHA-256 digest. A mismatch is report-only; remediation_authorized is
always false.

## Offline checks

~~~sh
python3 -m unittest discover -s tests -p 'test_provider_verification.py'
python3 -m py_compile scripts/provider_verification.py
for schema in schema/provider-identity.schema.json schema/provider-observation.schema.json schema/provider-verification.schema.json schema/provider-verification-result.schema.json schema/mirror-parity.schema.json; do
  python3 -m json.tool "$schema" >/dev/null
done
~~~

## Threat model

- Stable IDs are mandatory; matching names/paths are not identity proof.
- HTTPS-only host normalization rejects embedded credentials, query, and fragment.
- Secret-like keys are rejected recursively.
- Ambiguous or mismatched request/observation identity, unrecorded check evidence,
  unknown permissions, missing checks, stale evidence, and incomplete
  pagination/coverage cannot produce verified.
- Parity is limited to explicitly required refs and per-edge policy.
- Captured provider snapshots are untrusted; schema validity does not authenticate
  their origin. Signed evidence verification remains a separate responsibility.
- The module has no mutation API; no result grants authorization under #1011.

## Boundaries

This is a deterministic evaluator over fixtures/captured records. It does not
implement live GitHub/GitLab collectors, permission discovery, signed evidence
verification, or #985 integration glue. It must not be described as live provider
verification or live mirror parity.
