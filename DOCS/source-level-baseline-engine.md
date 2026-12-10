# FSA Agnostic Baseline Engine

**Stable proposed capability ID:** `agnostic-baseline`  
**Lifecycle:** pending canonical registration and exact-revision qualification under [#1168](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1168)  
**Initial implementation slice:** Source-Level Baseline Engine [#1258](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1258) / [draft PR #1259](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1259)  
**Authorization authority:** [#1011 Global Authorization Gate](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011)

## Purpose and scope

The Agnostic Baseline Engine defines, validates, pins, compares, and reports immutable, revision-specific observations. A baseline is evidence about an observed state; it is not a trust verdict, provenance attestation, policy decision, enforcement result, or authorization grant.

The existing Source-Level Baseline implementation is the first offline adapter/slice of this broader capability. It operates on a local Git working copy. It does not yet provide live provider adapters, remote ref discovery, central persistence, or a complete inventory of repository/provider state. Do not describe this milestone as end-to-end provider coverage.

## Ownership boundaries

| Component | Owns | Does not own |
|---|---|---|
| Agnostic Baseline Engine | Versioned observations, scope/completeness, canonical digests, drift/coverage comparisons | Trust decisions, policy, authorization, enforcement, writes |
| Source-Level Baseline slice | Local Git-index/worktree source observation and comparison | Remote/provider discovery or complete filesystem inventory |
| SHA Engine | Reusable hashing primitives and digest contracts | Declaring source trustworthy |
| Provenance Engine | Origin, custody, lineage, and provenance evidence | Replacing source inventory |
| Audit / Reporting | Durable event records and presentation | Duplicating a baseline database |
| Mutations Engine | Approved mutation planning and lifecycle | Writing source directly from a baseline finding |
| Global Authorization Gate (#1011) | Sole authorization authority | Delegating authority to baseline findings or clients |
| #1168 registry | Sole engine/capability registration authority | Treating a proposed ID or draft PR as operational |

## Initial source-level observation contract

The initial implementation operates on a local Git working copy without network access or credential lookup. It enumerates paths recorded in the exact `HEAD` commit tree, reads regular-file blobs and symlink targets from immutable Git objects, and records the checked-out commit, and records submodule gitlink commit IDs without claiming to inventory submodule contents.

The builder also detects tracked worktree/index divergence from `HEAD`. Such an observation may still be emitted for diagnosis, but it is marked incomplete and cannot be treated as a clean commit-pinned baseline. Content digests always describe the immutable `HEAD` tree, never staged or modified working-tree bytes. The inventory remains limited to paths in that commit tree; untracked and ignored files are outside this milestone.

Sensitive-path patterns are exclusions, not comprehensive secret detection. Sensitive contents are not emitted or hashed; their paths are classified as excluded and make the observation incomplete. Sensitive material can exist in paths that do not match the heuristic. Consumers must scope source worktrees appropriately and must not infer that unexcluded files are secret-free.

The builder reports incomplete when it cannot inspect a tracked path, encounters unsupported Git tree object types, detects tracked worktree/index divergence, sees an unmaterialized Git LFS pointer, or deliberately excludes sensitive-path content. Submodules are represented by their pinned gitlink object ID; nested source must be baselined separately.

## Manifest and comparison

The versioned manifest schema is `schema/source-baseline.schema.json`. Its canonical SHA-256 digest is calculated from stable manifest content. Entries are path-sorted and contain kind, Git mode, byte size where safe, and a digest only where content was actually observed.

Comparison classifies paths as added, removed, modified, unchanged, or unverified. A path whose content was deliberately excluded or could not be observed (including sensitive exclusions, unavailable entries, and unmaterialized LFS pointers) is unverified when present in both baselines; it is never mislabeled unchanged. Incompleteness propagates from either input. A missing or unverifiable observation never becomes a clean result.

## Mandatory safety invariants

- Baseline collection and comparison are read-only; no provider API, network, credential lookup, branch/ref update, mutation, or automatic remediation.
- A hash proves byte equality only relative to observed bytes; it does not prove origin, authorship, safety, or trust.
- Incomplete, stale, conflicting, inaccessible, unsupported, or unverified observations remain explicit and cannot be promoted to complete.
- A baseline never grants permission and cannot override #1011, #1254, #1326, or #1352.
- Any remediation requires a separate typed plan, a fresh #1011 authorization, and enforcement at the owning writer boundary.
- Registry membership, implementation presence, and operational qualification are separate states. Do not register at a guessed #1168 path or claim operational status before its canonical manifest contract and exact-revision evidence are accepted.

## Known limitations and next milestones

This first slice does not yet inventory untracked/ignored files, recursively inspect submodules, parse language/build/dependency contracts, query remote refs/providers, attest provenance, persist baselines centrally, or integrate with Dashboard/CLI/TUI/GUI. It is a local read-only source baseline primitive, not a complete FSA source governance engine.

Future work may add provider-neutral observation adapters, source-contract extractors, retention/persistence, provenance linkage, mirror-chain comparison, and audit/reporting integration only through reviewed contracts. Each adapter must report exact source revision, scope, coverage, freshness, provenance, and inaccessible/unsupported facts. Keep collection read-only unless separately authorized.
