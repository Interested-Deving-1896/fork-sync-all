# UAAPI consumer conformance

Status: **design baseline only — not an end-to-end conformance claim**.

This document records the contract boundary between the provider-neutral composer in
[UAAPI PR #12](https://github.com/Interested-Deving-1896/unified-agnostic-api/pull/12)
and the FSA-owned composer extracted in
[FSA PR #1652](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1652).

The UAAPI source under review is pinned at
`eb64719d4a647f18bfd739936cc0c7ca0770e2e9`. A consumer must pin an immutable
source revision; a moving branch name is not a dependency contract.

## Current implementation differences

| Concern | UAAPI at pinned revision | FSA extraction | Required consumer rule |
| --- | --- | --- | --- |
| Output envelope | `schema_version`, `collision_policy`, `routes` | `routes` only | Adopt the versioned UAAPI envelope before claiming interchangeability. |
| HTTP method | Validates and emits uppercase | Validates uppercase but preserves the source spelling in emitted route | Emit uppercase in the shared semantic result. |
| Adapter script | Resolves and emits repository-root-relative path | Preserves the route-manifest script spelling | Define root-relative paths as the shared representation; test against the pinned source. |
| Contract version | Numeric dotted version form in schema/composer | Any non-empty string | Align validation and test accepted/rejected values. |
| Prefix + root route | A route `/` resolves to the prefix itself | Direct concatenation currently yields a trailing slash | Define `/api/bdfs` + `/` as `/api/bdfs`. |
| Path resolution | Includes explicit symlink rejection and canonicalization | Uses repository-root containment resolution without the same explicit symlink rule | Do not infer equivalent path-validation semantics. Keep this separate from the non-security conformance work and require its own review. |

The first five rows are observable output/validation contract differences. The final
row is deliberately not treated as solved by this document or by matching happy-path
fixtures.

## Normative semantic result for cross-implementation fixtures

The shared result shape is:

```yaml
schema_version: "1.0"
collision_policy: reject
routes:
  - path: /api/bdfs
    method: GET
    script: integrations/bdfs/adapters/health.sh
    api_id: bdfs-api
    api_owner: Interested-Deving-1896/btrfs-dwarfs-framework
    api_contract_version: "1"
```

This is a semantic fixture, not a claim that the current FSA composer already emits
this exact result. The fixture deliberately exercises root-route prefixing, method
normalization, repository-root-relative script representation, and the envelope.

## Required conformance cases

Both implementations must be run offline against the same logical inputs and compared
after serialization:

1. Identical API ordering, route ordering, owner metadata, and API identifiers.
2. Lowercase and mixed-case method input normalize to the same uppercase method.
3. A prefixed root route maps to the prefix itself, without an extra trailing slash.
4. Adapter paths use the agreed repository-root-relative representation.
5. Contract-version acceptance and rejection cases are identical.
6. Route authentication metadata is preserved without being interpreted as execution
   permission.
7. Duplicate API IDs, duplicate order values, and route collisions fail consistently.
8. Disabled API entries do not load their route manifests.
9. The plan remains offline: no adapter is imported or executed and no service,
   provider, credential, host, repository, or downstream runtime is mutated.

Path-resolution and symlink behavior are not covered by a parity assertion here.
They require separate review; passing these semantic cases must not be represented as
security equivalence.

## Integration acceptance gates

- [ ] UAAPI PR #12 has an independently reviewed, immutable source revision.
- [ ] FSA consumer uses that exact revision and records it in its vendor/provenance
      metadata.
- [ ] Shared fixtures are consumed by both implementations, not copied into
      implementation-specific expected-output tests only.
- [ ] Cross-implementation semantic comparison passes on the exact candidate heads.
- [ ] FSA PR #1652 remains independently reviewable and exact-head CI is green.
- [ ] The older FSA #1070 → #1086 → #1325 stack is reconciled or explicitly superseded
      before any consumer integration is described as current.
- [ ] Runtime startup, route authorization, provider access, credentials, deployments,
      and mirror propagation remain separate gated work; this offline contract does
      not authorize or perform them.

Until these gates are satisfied, describe the state as **isolated composers with a
documented compatibility gap**, not as an integrated end-to-end API.
