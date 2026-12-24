# UAAPI consumer conformance

Status: **shared semantic fixture implemented; exact-head CI and independent review pending**.

This document records the contract boundary between the provider-neutral composer in
[UAAPI PR #12](https://github.com/Interested-Deving-1896/unified-agnostic-api/pull/12)
and the FSA-owned composer extracted in
[FSA PR #1652](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1652).

The UAAPI candidate is pinned for this comparison at
`e19a02f2f5b46d82cc858bfbe7de1f8c1435dc56`. Consumers must pin an immutable
source revision; a moving branch name is not a dependency contract.

## Semantic contract alignment

The FSA candidate now emits the same versioned envelope and normalizes the shared
route fields to the UAAPI representation:

| Concern | Shared semantic rule | FSA candidate |
| --- | --- | --- |
| Output envelope | `schema_version: "1.0"`, `collision_policy: reject`, `routes` | Implemented |
| HTTP method | Validate string methods and emit uppercase | Implemented |
| Adapter script | Emit repository-root-relative POSIX path | Implemented |
| Contract version | Numeric dotted form: `1`, `1.2`, or `1.2.3` | Implemented in composer and registry schema |
| Prefix + root route | `/api/bdfs` plus `/` becomes `/api/bdfs` | Implemented |

The UAAPI composer version expression was corrected in this candidate to match its
registry schema for dotted versions. Both PRs now include accepted/rejected version
cases.

## Shared executable fixture

Both repositories contain the same fixture files under
`tests/fixtures/multi-api-conformance/`:

- `registry.yml` — a BDFS extension with contract version `1.2`;
- `routes.yml` — a lowercase `get` method and root route `/`;
- `adapters/health.sh` — a harmless fixture file that is never executed;
- `expected.yml` — the exact semantic output, including the envelope, normalized
  method, root-relative adapter path, route prefix, owner and API contract version.

Each repository's unit suite runs its own composer against that same logical fixture
and compares the complete result to the shared expected YAML. This gives both
implementations an executable common acceptance target; it is not yet a single
cross-repository CI workflow, and both exact-head CI runs must pass.

## Deliberately separate path-resolution boundary

UAAPI includes explicit symlink rejection and canonicalization. FSA currently enforces
repository-root containment but does not have identical explicit symlink behavior.
This difference is not changed by the semantic alignment above and is not covered by
the shared fixture. Do not infer equivalent path-validation semantics or security
equivalence from these tests. Any change to that boundary requires separate scope and
review.

## Integration acceptance gates

- [ ] UAAPI PR #12 has an independently reviewed, immutable source revision.
- [ ] FSA consumer integration uses that exact revision and records it in its
      vendor/provenance metadata.
- [ ] The shared fixture tests pass on the exact heads of both PRs.
- [ ] FSA PR #1652's complete exact-head CI is green.
- [ ] The older FSA #1070 → #1086 → #1325 stack is reconciled or explicitly superseded
      before any consumer integration is described as current.
- [ ] Runtime startup, route authorization, provider access, credentials, deployments,
      and mirror propagation remain separate gated work; this offline contract does
      not authorize or perform them.

Until these gates are satisfied, describe the state as **semantic composer contract
aligned, consumer integration still pending**, not as a fully activated end-to-end API.
