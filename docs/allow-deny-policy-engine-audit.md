# Allow & Deny Policy Engine — implementation boundary and specialist capabilities

Issue: [#1254](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1254)  
Architecture owner: Global Authorization Gate [#1011](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011)  
Canonical engine registry: [#1168](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1168)

## Ownership

The Allow & Deny Policy Engine is a deterministic, side-effect-free policy capability consumed by #1011. It is not an authorization authority. #1011 alone decides whether a protected operation is authorized. #1326 and #1352 retain enforcement, writer-boundary coverage, and independent verification ownership.

Domain registries remain authoritative for their own facts (for example OTA opt-in, template propagation, mirror membership, and provider-host trust). The policy evaluator consumes typed facts; it does not clone those registries.

## Mandatory Inclusion/Exclusion specialist capability

**Proposed stable capability ID:** `agnostic-mandatory-inclusion-exclusion`  
**Lifecycle:** implementation proposal; not registered or operational pending the accepted #1168 manifest contract and exact-revision evidence.

Mandatory inclusion and exclusion are expressed as specialist control arrays within the existing versioned policy bundle:

- `mandatory_inclusions`: exact item identities that must be present when their request scope matches.
- `mandatory_exclusions`: exact item identities that must be absent when their request scope matches.
- Both use exact-match scope selectors; wildcard expansion and implicit inheritance are not supported.
- A matching exclusion overrides a matching inclusion and every ordinary allow. A conflict is a denial, not a precedence ambiguity.
- Missing, malformed, incomplete, mismatched, or unverifiable selection evidence fails closed.
- Exceptions are not implemented in this slice. Any future exception must be narrowly scoped, attributable, approved, time-limited, and subordinate to #1011's non-overridable deferrals and platform protections.

The evaluator accepts a separate `verified_selection` input from a trusted read-only inventory/evidence verifier. It requires the evidence item set to match the request exactly, requires `verified_selection.source_revision` to equal the request's `source_revision`, and verifies a canonical digest over the completeness flag, sorted items, exact source revision, evidence reference, verification timestamp, and expiry timestamp. The evaluator rejects evidence verified in the future, expired at evaluation time, or with an invalid validity window. The digest binds the selection evidence to a revision, evidence record, and validity window, but it is not an authenticity signature: the evaluator does **not** authenticate the evidence source or prove freshness. A trusted verifier must establish those properties before supplying the input; caller-asserted or unverified data must never be treated as trusted selection evidence. Synthetic fixtures are used only in offline tests.

## Evaluation semantics

- Explicit deny overrides allow; default is deny.
- Mandatory global deferrals are trusted control-plane input, never user-editable policy-bundle data.
- Mandatory inclusions/exclusions are obligations, not permissions. They cannot create an allow rule.
- A policy match is eligibility, not authorization. Unmet obligations, constraints, mandatory requirements, or evidence checks keep the result denied.
- Exact request binding includes action, plan digest, and operation ID. A changed plan or target requires a fresh evaluation.
- Policy digests and matched control IDs are returned for auditability; no credentials or secret values are accepted or emitted.

## Existing inventory and migration boundary

The initial inventory in the parent PR distinguishes template-propagation allowlists, OTA blocklists/registries, mirror-chain manifests, dispatch catalogs, and provider-host trust. Their owners retain domain semantics. This implementation does not migrate or rewrite those sources and does not wire production dispatch or writer paths.

## Validation and limitations

Offline tests cover default deny, deny-overrides-allow, non-overridable trusted deferrals, request binding, mandatory inclusion, mandatory exclusion, exclusion precedence, missing selection evidence, digest mismatch, stale/future evidence, and duplicate IDs. The schema remains backward-compatible with existing v1 bundles by making the new control arrays optional.

No live policy activation, provider request, dispatch, source write, mirror propagation, credential/settings change, publication, signing, deployment, installation, cancellation, or cleanup is included. Registration, production integration, enforcement wiring, and operational qualification remain pending.
