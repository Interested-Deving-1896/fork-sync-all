# crypto-notes ingestion boundary

FSA is the orchestration and evidence layer for read-only intake of crypto-notes. It does not own cryptographic policy, research correctness, or a new authorization system.

## Pinned source
- Commit/tree: a9d52cd52f439085d5bcb306a8c318cd258878e9
- 54,740 entries: 50,550 blobs and 4,190 trees.
- 535,256,474 aggregate blob bytes; one substantive note, threshold ML-DSA.
- No source code or scripts were executed.

## Required flow
1. Resolve the immutable source commit and recursively inventory its tree.
2. Record path, Git blob SHA, content digest, type, declared license, third-party origin and review state.
3. Apply existing FSA #1011 Global Authorization Gate, deny-by-default.
4. Reuse canonical engine registry #1168 and workflow binding #1175; no parallel registry, runner, token or policy plane.
5. Emit provenance/evidence manifests and source-change reports.
6. Require independent human review before copying, executing, packaging, mirroring or promoting artifacts.

## Initial disposition
- Permit metadata-only inventory and provenance capture; link to source artifacts by immutable identity.
- Deny automatic execution of scripts, build tools, tests, benchmarks, proofs and binaries.
- Deny dependency installation, network access, secret access, credentials and provider writes.
- SHA-256 establishes byte identity only, not authenticity or cryptographic correctness.
- MIT/CC0 top-level licensing excludes third-party material; file-level rights review is mandatory before copying.

Offline fixtures should cover pinned tree parsing, path normalization, digest generation, license-unknown denial, third-party quarantine, source drift, corpus limits and deterministic evidence. Tests must not fetch or execute source. This design does not authorize live provider operations, mirror propagation, protected dispatch, token changes, releases, deployments or source execution.