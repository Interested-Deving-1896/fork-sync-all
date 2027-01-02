# Agnostic Fresh-Branch Reconstruction Engine

## Purpose and separation of responsibilities

AFBRE plans a separate reconstruction candidate from a revision-pinned source history and a newly observed target base. It does not update the original PR/MR branch. Existing-branch synchronization remains the responsibility of Branch Synchronization Engine (#983).

## Verified evidence requirement

A snapshot is untrusted input, not proof of repository state. Before a plan can be marked `planned`, the CLI requires a local Git repository via `--git-repository` and performs read-only inspection:

- the `origin` remote must identify the declared `github.com/owner/name` repository;
- target base, source base, source head, and every listed source commit must resolve to Git commit objects;
- each supplied parent list must exactly match the parents read from the Git object database;
- the oldest-first source commits must form the exact linear chain from source base to source head;
- duplicate commits, merges, roots inside the replay range, gaps, and mismatches fail closed.

The inspector does not checkout files, execute hooks, run source-provided commands, or trust caller-supplied parent metadata. This local inspection authenticates consistency with the inspected clone; it does not attest to the clone's freshness or remote server state. Callers must obtain/fetch refs from the authoritative provider through separately authorized, trusted acquisition tooling and record the exact observed SHAs.

## Input and use

Input schema: `schemas/fresh-branch-reconstruction.schema.json`.

```sh
python3 scripts/fresh_branch_reconstruction_engine.py \
  --input reconstruction.json \
  --git-repository /path/to/authoritative-clone \
  --format json

python3 scripts/fresh_branch_reconstruction_engine.py \
  --input reconstruction.json \
  --git-repository /path/to/authoritative-clone \
  --verify-patches ./patches
```

Each patch descriptor must pin both a lowercase SHA-256 digest and its exact positive byte length (bounded to 64 MiB per artifact). AFBRE passes both values to AVPAE; the verifier rejects either mismatch while reading from the same no-follow file descriptor. Patch artifacts are opened component-by-component relative to a directory descriptor with no-follow flags where supported. The digest is computed from the same opened file descriptor, which is checked as a regular file. Windows drive-qualified, drive-relative, UNC, absolute, backslash-separated, and traversal paths are rejected. The implementation requires POSIX descriptor-relative file APIs for this verification path; unsupported platforms fail closed.

Git refs are checked against Git's forbidden syntax and component rules. Repository owner/name components are validated independently rather than accepted merely because the string contains one slash.

## Reconstruction rules

- Exact full object IDs and complete oldest-first history are required.
- Only a linear one-parent chain is eligible for automatic planning.
- Changed paths are retained as review evidence; they do not prove patch applicability.
- A blocked plan contains no replay actions.
- Patch artifacts are digest-verified, never applied by the planner.
- Cross-repository reconstruction requires a separately scoped provider adapter and policy.

## Lifecycle and safety boundary

Discover (read-only evidence) → Plan (AFBRE) → Qualify (future isolated executor) → Publish (future provider adapter) → Review → Integrate (outside AFBRE).

This implementation remains a read-only planner. It does not create refs, apply patches, execute hooks, run guest code, push, rebase, merge, dispatch workflows, or propagate mirrors. Independent Git inspection is necessary but not sufficient for end-to-end qualification: authoritative remote acquisition, disposable isolated execution, provider write adapter, independent review, and #1011/#1168/#1175 gates remain separate requirements.
