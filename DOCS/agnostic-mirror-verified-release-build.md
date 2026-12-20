# Agnostic Mirror Verified Release Build Engine

## Purpose

The Agnostic Mirror Verified Release Build Engine (AMVRBE) is the release eligibility and package-manifest layer above the Agnostic Full Pipeline Assembly Engine (AFPAE). It creates a deterministic, content-addressed release manifest for the Meta Mirror BDFS Blended Namespace only when one repository identity and source revision has passed source assembly, the actual full-pipeline workflow-group execution, every required mirror destination, a project-specific Rust build attestation, and trusted evidence verification.

This engine is intended to package eligible repositories including FSA itself. A mirror success alone is never sufficient. Missing, stale, partial, mismatched, or untrusted evidence blocks packaging.

## Required release chain

1. Identify the repository by forge, owner, name, canonical URL, and exact 40-character source commit SHA.
2. AFPAE reports a verified source assembly for the required workflow group (full-chain-flush).
3. A separate full-pipeline execution record proves the entire workflow group succeeded for that same source revision. It must include a complete stage inventory, a successful result for every stage, and an immutable pipeline run ID. Assembly verification is not a substitute for execution success.
4. The mirror run succeeds for every required destination (OSP, OOC, and GitLab by default).
5. Every mirror destination reports the exact same 40-character source commit SHA as the assembly and pipeline run.
6. A Rust build attestation reports a successful locked, network-disabled build for that exact source revision, including toolchain, target, Cargo.lock digest, and artifact SHA-256.
7. A trusted evidence verifier confirms the attestation statement and evidence bundle.
8. The engine emits a deterministic package manifest. The manifest is eligible for BDFS ingestion but is not itself published or installed.

## Important Rust boundary

There is no general-purpose, semantics-preserving way to translate arbitrary Git repositories written in C, C++, Python, Go, shell, Java, or other languages into Rust. The engine therefore requires a project-specific Rust build profile/adapter and verifies its output and provenance. Projects without a valid Rust build profile are blocked rather than silently relabelled as Rust. Rust build jobs must run in an isolated, unprivileged, network-disabled environment; this offline verifier never executes repository build scripts.

The intent is to provide a Rust-compiled release representation and typed integration layer, not to claim that every source file in every repository has been mechanically translated into Rust.

## Evidence contract

The evidence contract is defined in schemas/mirror-verified-release-evidence.schema.json and policy in config/mirror-verified-release-build.json. Evidence must bind repository identity, assembly, full-pipeline run/stages, mirror destinations, Rust build and trusted-verifier statements to one source revision.

The first implementation validates critical fields and emits a package manifest with SHA-256 identity. It is not yet a complete cryptographic supply-chain verifier: the trust object must come from a separately trusted verifier, not self-asserted JSON. The current gate validates evidence structure and consistency but does not independently query GitHub/GitLab or verify signed attestations.

## CLI

    python scripts/mirror_verified_release_build.py --evidence /path/to/evidence.json --policy config/mirror-verified-release-build.json --output /tmp/meta-mirror-release/manifest.json

Exit status is 0 only when all required evidence is eligible; 2 means blocked or invalid input. The output always records publication, namespace mutation, provider writes, and merge as false.

## Safety and ownership

- #1011 remains the sole authorization authority.
- AFPAE remains the source-assembly authority.
- The verifier does not execute workflow/build code, access the network, write providers, update branches, publish packages, mutate BDFS namespaces, merge, or propagate mirrors.
- A later publisher must consume this exact content-addressed manifest and obtain a fresh #1011 decision for the exact operation at the final write boundary.
- BDFS owns storage, indexing and hybrid client/server delivery; FSA owns pipeline/mirror provenance and release eligibility; KPort owns KDE-first discovery and user-facing package integration.
- A green eligibility manifest is not authorization to publish, install, deploy, or merge.

## Future acceptance criteria

1. Cryptographic attestation verification and signer identity policy.
2. Full-pipeline stage evidence binding and exact run IDs from the workflow-group engine.
3. Mirror-provider adapters with destination commit equality and ancestry verification.
4. Project-specific Rust build profiles and reproducible isolated builds.
5. BDFS transactional ingest, immutable package storage, index reconciliation, and rollback.
6. KPort/Discover package metadata, trust display, compatibility filtering, and update/uninstall lifecycle.
7. Fake-provider and fake-namespace tests proving dry-run has zero writes.
8. Independent review and CI before enabling any publisher.
