# Agnostic Fresh-Branch Reconstruction Engine

## Purpose

The Agnostic Fresh-Branch Reconstruction Engine (AFBRE) rebuilds the *intended change set* of an existing branch or PR/MR on a newly observed authoritative base. It is distinct from:

- Branch Synchronization Engine, which classifies branch ancestry and plans safe PR branch refreshes;
- Branch Topology, which discovers dependency relationships between branches;
- provider-native rebase/update-branch operations, which mutate an existing branch;
- Fork-Sync-All source synchronization and mirror propagation.

AFBRE is intended for stale or divergent work where a blind rebase is unsafe. It preserves the original source branch and produces a separate reconstruction candidate rooted at an exact target-base SHA.

## Initial implementation

The first implementation is a provider-neutral, read-only planner. It consumes a revision-pinned JSON snapshot and emits a deterministic, oldest-first patch replay plan. It does not yet create branches or apply patches.

```sh
python3 scripts/fresh_branch_reconstruction_engine.py --input reconstruction.json --format json
python3 scripts/fresh_branch_reconstruction_engine.py --input reconstruction.json --format markdown
python3 scripts/fresh_branch_reconstruction_engine.py --input reconstruction.json --verify-patches ./patches
```

Input schema: `schemas/fresh-branch-reconstruction.schema.json`.

The snapshot pins repository identity, target base repository/ref/SHA, source ref/base/head SHAs, completeness evidence, and each source commit's exact parent list, patch artifact path and SHA-256, and changed-path inventory. Commits must be supplied oldest-first. Patch artifacts are verified by digest without being applied.

## Reconstruction rules

- The target base must exist and its protection state must be explicitly known. A protected target base is acceptable because reconstruction creates a separate feature branch and never updates the base; the future executor must preserve that boundary.
- The source commit range and changed-path inventory must be complete and terminate exactly at the pinned source head.
- Linear commits are replay candidates. Merge commits, root commits in the replay range, discontinuous history, duplicate commits, missing inventory, or cross-repository targets block automatic planning.
- A blocked plan contains no replay actions. Unknown or incomplete evidence is never treated as safe.
- Patch paths must be relative, traversal-free paths. Optional artifact verification rejects symlinks, missing files, path escapes, and SHA-256 mismatches.
- Changed paths are retained as review evidence; they are not interpreted as proof that patches apply cleanly to the target base. A later executor must run isolated applicability checks against the exact base and report conflicts rather than guessing.

## Future execution adapter contract

A future executor must be separately enabled and provider-scoped. Before writing, it must re-read the authoritative base and verify its SHA is unchanged; create a uniquely named branch from that exact SHA; apply only digest-verified patches in deterministic order inside an isolated worktree; stop on the first conflict; run required validation; record source-to-reconstruction provenance; and read back the resulting branch head. Writes must use compare-and-swap/ref leases where supported and be idempotent.

The executor must never overwrite or delete the original source branch, force-push, silently drop commits, resolve conflicts by guessing, merge the PR/MR, or propagate mirrors. Cross-provider operation requires explicit source and target adapters and a declared authority policy. Secrets, tokens, and credential material must never enter snapshots or reports.

## Current safety boundary

This release only validates evidence and emits a plan. It does not create refs, apply patches, execute hooks, run guest code, push, rebase, merge, dispatch workflows, or modify provider state. A planned result is not proof that patches apply cleanly or that the reconstructed code passes tests.
