# FSA Source-Level Baseline Engine

**Status:** read-only implementation milestone  
**Tracking:** [#1258](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1258)  
**Authorization authority:** [#1011 Global Authorization Gate](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011)

## Purpose

The Source-Level Baseline Engine creates deterministic, versioned observations of repository source state and compares later observations against an explicitly selected baseline. A baseline is evidence about a source snapshot; it is not a security verdict, provenance attestation, policy decision, or authorization grant.

## Ownership boundaries

| Component | Owns | Does not own |
|---|---|---|
| Source-Level Baseline Engine | Source snapshot manifest, completeness, canonical digest, drift comparison | Trust decisions, provenance claims, policy, provider writes |
| SHA Engine | Reusable hashing primitives and digest contracts | Declaring source trustworthy |
| Provenance Engine | Origin, custody, lineage, and evidence provenance | Replacing source inventory |
| Mirror-chain Recovery Engine | Diagnosing source/mirror divergence and recovery plans | Automatically resetting or synchronizing refs |
| Audit / Reporting | Durable event records and presentation | Duplicating a baseline database |
| Mutations Engine | Approved mutation planning and lifecycle | Directly writing source from a baseline finding |
| Global Authorization Gate (#1011) | Sole authorization authority | Delegating authority to baseline findings or clients |

## Initial implementation contract

The first implementation operates on a local Git working copy without network access or credential lookup. It enumerates paths recorded in the Git index, records the current checked-out commit, hashes regular-file bytes and symlink targets, and records submodule gitlink commit IDs without pretending to inventory submodule contents.

Sensitive-path patterns are excluded from content hashing. This is a heuristic exclusion list, not comprehensive secret detection: sensitive material can exist in files whose names do not match the patterns. The manifest records an excluded path and its classification, not the file contents or a content digest. Because those bytes are deliberately unobserved, any baseline containing a sensitive-path exclusion is marked incomplete and carries an explicit incompleteness reason. Consumers must scope source worktrees appropriately and must not treat other files as guaranteed secret-free. The inventory is intentionally limited to tracked/index paths; untracked and ignored files are outside this first milestone. Consumers must not mistake this scope for a complete filesystem inventory.

The builder reports complete=false when it cannot inspect a tracked path, encounters unresolved index stages or unsupported file types, sees a Git LFS pointer without the corresponding object content, or deliberately excludes sensitive-path content. Submodules are represented by their pinned gitlink object ID; their nested source must be baselined separately.

## Manifest and comparison

The manifest schema is versioned at schema/source-baseline.schema.json. Its canonical SHA-256 digest is calculated from stable manifest content with observation metadata excluded. Entries are path-sorted and contain kind, Git mode, byte size where safe, and digest where content was actually observed.

Comparison classifies paths as added, removed, modified, unchanged, or unverified. A path whose content was deliberately excluded or could not be observed (including sensitive exclusions, unavailable entries, and unmaterialized LFS pointers) is reported as unverified when present in both baselines; it is never mislabeled unchanged. The comparison propagates incomplete status from either input and never turns missing evidence into a clean result. The comparator is read-only.

## Safety invariants

- No provider API, network access, credential access, mutation, branch/ref update, or automatic remediation.
- A hash proves byte equality only relative to the observed bytes; it does not prove origin, authorship, safety, or trust.
- Incomplete observations remain incomplete and must not be used as clean baselines.
- Sensitive-path exclusions have no content digest and force an incomplete observation.
- Baseline findings may be consumed by provenance, SHA, mirror recovery, audit, reporting, and Mutations Engine planning, but cannot authorize or execute changes.
- Any remediation requires a separate typed plan, #1011 authorization, and the owning writer boundary.

## Known limitations and next milestones

This implementation is a local read-only baseline primitive, not a complete FSA source governance engine. It does not yet inventory untracked/ignored files, recursively inspect submodules, parse language/build/dependency contracts, query remote refs, attest provenance, persist baselines centrally, or integrate with Dashboard/CLI/TUI/GUI. Those require explicit contracts and tests rather than implicit claims.

Next steps: add provider-neutral repository adapters, explicit source-contract extractors, durable baseline storage and retention, provenance linkage, mirror-chain comparison, audit/reporting integration, and Dashboard presentation. Keep all collection read-only until each adapter's scope and permissions are reviewed.
