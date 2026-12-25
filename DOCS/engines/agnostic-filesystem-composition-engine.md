# FSA Agnostic Filesystem Composition Engine

## Role

FSA coordinates the filesystem-composition federation; it does not implement a filesystem or become a competing mount manager.

- KPort is the canonical owner of the versioned request/capability schema and package-facing semantics.
- BDFS owns isolated mount execution, kernel/FUSE qualification, filesystem tests and host-side evidence.
- FSA owns immutable upstream pins, source/license provenance, schema pinning, compatibility policy, idempotent orchestration and gated promotion.

## Source inventory

The proposal registry records two distinct backends:

| Backend | Upstream | Pinned fork commit | License | Intended use |
|---|---|---|---|---|
| pkgfs | andrewchambers/pkgfs | 60835cf20307681c6d7bbb3047b27017ac776f2d | GPL-2.0 | Read-only package-root union, first-root-wins |
| mergerfs | trapexit/mergerfs | b302cc7d5e818a1918b1394be9b2561b678cc38e | ISC | Policy-driven multi-path union |

Both pinned commits are unsigned. pkgfs is a legacy source snapshot whose fork commit dates to 2020-12-11. mergerfs includes a modified bundled libfuse and additional vendored dependencies that require inventory and license review. Its LICENSE and Debian copyright identify ISC, while GitHub's license classifier returns NOASSERTION; the classifier discrepancy requires explicit legal review. These facts are evidence inputs, not approval.

## Canonical contract pin

KPort owns the canonical schema:
- Repository: Interested-Deving-1896/KPort
- Path: schemas/agnostic-filesystem-composition/v1/filesystem-composition-contract.schema.json
- Schema commit: `bc09a67e488aec23c6a61cb90d89803632501bc7`
- Version: 1.0.0
- Dialect: JSON Schema Draft 2020-12

FSA must verify the pinned schema bytes and preserve this exact revision in downstream consumers. Schema evolution originates in KPort; consumers do not fork the contract semantics.

## Governance and safety

Registry status is proposal-only. No live source registration, privileged workflow dispatch, mount operation, host mutation, mirror propagation, release, package publication or production activation is enabled by this proposal.

FSA must reject:
- mutable source refs or missing full commit hashes;
- unknown or incompatible license identifiers;
- unsigned source pins when policy requires signed provenance;
- schema revision or digest mismatches;
- backend capability claims not qualified by BDFS for the target kernel, architecture and FUSE interface;
- execution requests lacking independently authenticated host-broker evidence and explicit authorization.

The v1 request contract is plan-only by construction. A successful JSON contract test does not authorize execution.

## Required evidence chain

For any future execution, evidence must bind the exact upstream source commit, KPort schema revision and digest, adapter/toolchain digest, guest image and kernel/FUSE capability profile, mount policy digest, input artifact digests, mount lifecycle, output inventory and cleanup result. Host identity and signatures must be independently verified; caller declarations are not trusted evidence.

FSA should orchestrate only after BDFS reports a qualified disposable Incus VM and KPort provides a package-consistent request. Fail closed on missing, stale, unsigned or mismatched evidence.

## Current status

This change adds a proposal-only registry, pinned schema snapshot, documentation, and offline structural tests. It does not activate the registry or execute either upstream project. No build, mount, package installation, attestation, mirror propagation or release has occurred.
