# Agnostic Git Repository Verified Release Build Engine

## Purpose

The Agnostic Git Repository Verified Release Build Engine (AGRVBE) is the upstream, repository-neutral source release gate for FSA. It consumes evidence emitted by the existing **FSA Git-Source** pipeline; it does not introduce a second clone/fetch implementation or bypass Git-Source. Its output is a deterministic, content-addressed release manifest bound to one repository identity and one immutable commit.

## Pipeline relationship

1. FSA Git-Source resolves the requested repository/ref and records the exact commit SHA.
2. Git-Source produces a source bundle and a fetch-run identifier.
3. An integrity verifier confirms the bundle and the resolved commit/object format.
4. FSA source-policy validation confirms the repository identity, revision and configured source policy.
5. A trusted verifier statement binds the evidence to the same source revision.
6. This engine validates the evidence offline and emits a content-addressed Git repository release manifest.

The first implementation consumes the Git-Source evidence contract. It does not itself clone repositories, execute build scripts, access a provider, or independently validate cryptographic signatures. Evidence producers must be trusted and source-bound.

## Separation from downstream release engines

This engine produces a **verified Git repository source release candidate**. It does not claim that the repository passed the entire Full Pipeline Workflow Group, mirror synchronization, Rust compilation, or package publication.

The Agnostic Mirror Verified Release Build Engine remains a stricter downstream gate. It must separately require AFPAE assembly, actual full-pipeline execution, successful OSP/OOC/GitLab mirror evidence, project-specific offline Rust build evidence, and trusted verification. A Git-Source release manifest alone must never make a repository eligible for the Meta Mirror BDFS Blended Namespace.

## Evidence and CLI

Evidence schema: `schemas/git-repository-verified-release-evidence.schema.json`.

Policy: `config/git-repository-verified-release-build.json`.

```sh
python scripts/git_repository_verified_release_build.py \
  --evidence /path/to/git-source-evidence.json \
  --policy config/git-repository-verified-release-build.json \
  --output /tmp/fsa-git-release/manifest.json
```

Exit status is 0 only when all required evidence is eligible; 2 means blocked or invalid input. The output records publication, provider writes, namespace mutation and merge as false.

## Safety and governance

- #1011 remains the sole authorization authority.
- Default behavior is offline validation and planning only.
- No Git fetch, workflow execution, repository-code execution, provider write, branch publication, release publication, namespace mutation, merge, or deployment occurs.
- This engine is an upstream source-release producer; it cannot override downstream full-pipeline, mirror, Rust, BDFS, or KPort policy.
- Cryptographic signature verification, signer policy, live Git-Source adapters and release publishing remain separate future capabilities requiring independent review and operation-specific authorization.
