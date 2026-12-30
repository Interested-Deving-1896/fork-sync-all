# Agnostic BDFS To Git LFS Engine

## Status

Version 1.0.0 is an **offline admission and plan-only prototype**. It has no network client, credentials, upload command, Git writer, quota API, or deletion capability. A successful plan is not a publication receipt, does not establish quota availability, and is not permission to upload. The machine-readable result explicitly reports `publication_status: blocked-not-authorized` and `decision: plan-only-review-required`.

## Ownership

- BDFS owns artifact production, canonical identity, immutable manifests, provenance, verification, storage and retention.
- FSA owns admission policy, authorization, destination planning, provider orchestration (future gated work), operation correlation and publication receipts.
- Git LFS is an optional transport copy, never the canonical BDFS store.
- KPort owns package recipes, target tuples and package-format semantics.

This work complements FSA issue #1197 (BDFS packaging), #1216 (Store federation), #1044 (source-history LFS preservation) and #1825 (this engine). It does not change the existing `use_git_lfs` behavior in `.github/workflows/merge-to-monorepo.yml`.

## Offline interface

Request contract: `contracts/bdfs-to-git-lfs-request.schema.json`.

Run the self-test:

```sh
python3 fsa-api/core/engines/bdfs_to_git_lfs/engine.py --self-test
```

Create a plan from a JSON request and a local artifact root:

```sh
python3 fsa-api/core/engines/bdfs_to_git_lfs/engine.py \
  --request request.json --artifact-root ./verified-artifacts
```

The planner requires a BDFS artifact ID, immutable manifest digest, exact source commit/tree, recipe/toolchain/build provenance, verification evidence, explicit destination and artifact SHA-256/size. It rejects unverified artifacts, digest/size mismatch, unsafe paths, symlinks and files outside the artifact root. It emits the standard Git LFS pointer text but does not write that pointer into a repository. The result always keeps publication blocked and labels quota evidence `not-inspected`; it must never be interpreted as an upload-ready or quota-cleared decision.

The 2 GiB local ceiling is a conservative admission policy, not a claim about GitHub's current per-file limit. Provider capability and quota must be separately discovered and recorded before any future publication workflow.

## Publication remains disabled

A future publisher must be a separate adapter and must require:
1. exact operation-bound authorization under FSA Global Authorization Gate (#1011);
2. independently reviewed credential boundary and least-privilege scope;
3. fresh destination-specific LFS storage and bandwidth/budget evidence;
4. deterministic staging and a second digest/size check;
5. read-back verification of the exact destination LFS OID and size;
6. immutable receipt bound to BDFS artifact ID and manifest digest.

Unknown/stale/exhausted quota, ambiguous upload completion, missing evidence or denied authorization must fail closed. No auto-upload on build/commit, retries without bounds, overwrite, deletion, garbage collection, billing changes, budget changes, release, deployment or mirror propagation are included.

## Test coverage

The dependency-free self-test covers valid planning and pointer identity, tampered bytes, unverified evidence and destination path traversal. The PR workflow runs only this offline self-test and a Python syntax check; it has read-only repository permissions.
