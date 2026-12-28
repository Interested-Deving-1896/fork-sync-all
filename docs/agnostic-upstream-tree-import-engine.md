# Agnostic Upstream Tree Inventory & Change-by-Change Import Engine

**Status:** offline planner foundation; proposal/registration pending.  
**Stable proposed ID:** `agnostic-upstream-tree-import`  
**Canonical issue:** [#1764](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1764)

## Responsibility

This engine answers a narrow question: given an immutable upstream revision and an immutable downstream revision, which individual upstream changes are suitable to propose for downstream import, which need adaptation or review, which already exist, and which must be blocked?

It is not a wholesale fork-sync or mirror engine. It does not copy repositories, update refs, execute source code, resolve conflicts automatically, or merge pull requests.

## Ownership boundaries

- [#1621 — Agnostic Main Tree Engine](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1621) owns canonical Git tree identity, structural inventory, object metadata, coverage and tree comparison. This engine consumes its complete, immutable snapshot evidence through a projection/adapter; it does not implement another tree walker.
- [#1359 — Registered Import Assessment & Ecosystem Assimilation](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1359) owns portfolio-level source disposition, ecosystem fit, license/provenance assessment and code-assimilation suitability. This engine consumes those decisions rather than reclassifying whole repositories.
- #1498 owns layout reconciliation; #1074 owns submodule/directory semantics.
- #1046/#1049 own provider adapters and integration sequencing.
- #1168 is the sole engine registration authority; #1175 owns workflow bindings; #1136 owns dispatch.
- #1011 remains the sole authorization authority. #962 owns end-to-end orchestration and completion verification.

## Current offline input contract

The first implementation accepts a JSON projection with schema version `fsa-upstream-tree-import-input/v1`. Source and target must each identify provider, repository, immutable repository ID, ref, full commit SHA, root tree SHA and observation timestamp. Each tree entry carries a normalized path, Git mode, blob SHA, optional size, provenance state, license state and security state.

The projection is an adapter boundary, not a replacement for the Main Tree snapshot schema. The input must be built from complete Main Tree evidence and the source-level assessment; this implementation does not fetch or inspect provider repositories itself.

## Per-change dispositions

| Disposition | Meaning |
|---|---|
| `import` | Explicitly reviewed additive file proposal; not permission to write |
| `adapt` | Useful change requires downstream adaptation |
| `already-present` | Exact blob and mode already match |
| `conflict` | Existing target content differs or ownership is incompatible |
| `defer` | Evidence, license, security, dependency or human decision is missing |
| `reject` | Unsafe, unsuitable, out of scope or target-only content that must be preserved |

Only an absent upstream path with verified provenance, compatible license, clear security state, and a regular-file mode (`100644` or `100755`) can enter the proposed additive import list. Symlink (`120000`) and gitlink/submodule (`160000`) entries are deferred until dedicated link/submodule review exists. Cross-snapshot path collision checks are case-fold aware, including file-versus-directory parent collisions. Existing target files cannot be replaced by this initial implementation. Upstream-absent/target-present paths are preserved and never scheduled for deletion. A rename is not inferred from matching names or content; until a future evidence-backed rename contract exists, it appears as separate addition/removal observations.

## Commands

```sh
python3 scripts/agnostic_upstream_tree_import.py input.json
python3 scripts/agnostic_upstream_tree_import.py input.json --output plan.json
pytest -q tests/test_agnostic_upstream_tree_import.py
```

The planner is deterministic and read-only. Its plan includes a SHA-256 content digest, explicit blockers, source/target revision identity, and immutable `execution_authorized: false` and `staging_enabled: false` fields.

## Current limitations

- No provider collector, upstream history traversal, patch-ID computation, rename detection, or Main Tree snapshot adapter is implemented yet.
- No automatic code import, branch creation for imported source changes, cherry-pick, patch application, push, PR/MR update, or merge is implemented.
- The input and output projections have versioned schemas; the projection still requires an adapter from the canonical #1621 snapshot and #1359 assessment evidence before external consumers can rely on it.
- Workflow binding and engine registration are not claimed. They remain pending canonical review under #1168/#1175.
- Offline tests do not establish live provider coverage, license clearance, build success, or operational readiness.

## Safety

Do not execute untrusted upstream code as part of inventory or planning. Never treat an `import` disposition as authorization. Any future staging implementation must be a separate, exact-target operation with expected-old SHA checks, an operation-bound #1011 decision, a dedicated branch/PR, independent review and fresh read-back verification. No mirror writes, default-branch updates, force pushes, deletions, merges, workflow dispatches, releases or deployments are in scope.
