# crypto-notes ingestion boundary

FSA is the orchestration and evidence layer for read-only intake of crypto-notes. It does not own cryptographic policy, research correctness, or a new authorization system.

## Pinned source
- Commit/tree: a9d52cd52f439085d5bcb306a8c318cd258878e9
- The pinned root tree has 54,740 entries in the earlier recursive inventory (50,550 blobs and 4,190 trees); aggregate blob bytes were 535,256,474.
- The pinned `notes/` tree is `4ecb18cf25e7c2165de5a44781afb575aa3b4a35` and contains **223 numbered topic directories**. The earlier phrase “one substantive note” was inaccurate and is withdrawn; the 223-topic corpus must not be reduced to the threshold ML-DSA topic. Detailed static soundness and generated-vector review so far has focused on `000001-threshold-ml-dsa`; that does not imply equivalent review of the other topics.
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

## Evidence classification (required)

Do not record one repository-wide `verified` boolean. The pinned note's own `SOUNDNESS.md` separates kernel-checked Lean theorems, paper arguments, tests, assumptions and trusted components. Its machine-code proofs cover four programs in two honest-majority Moulin forms on x86-64 and AArch64, not every crate or design. Rust refinement depends on Charon/Aeneas and stated laws; some laws are checked against code only by inspection. Timing claims for crates are tested, not generally proved. Many bounds are paper arguments, and the proof chain depends on hardness, random-oracle and processor-model assumptions.

FSA evidence records should therefore be artifact- and claim-scoped: exact theorem/design/program, source blob and toolchain identities, model and assumptions, trusted base, premise-check status, architecture/target, whether evidence is kernel-checked, argued or tested, and reviewer sign-off. Missing evidence is `unknown`, never `pass`.

Operational duties named by the research (fresh randomness, nonce non-reuse, approvals, counters, rollback/cloning protection, erasure and committee binding) must be separate policy controls and threat-model items. A successful CI run or proof artifact does not attest that a deployed operator follows them.



## Verified input provenance

The canonical Framework audit now records independent byte-level verification of all 19 SHA-256 input digests in the pinned threshold ML-DSA `cases.txt` header against exact NIST ACVP-Server, Wycheproof crate-source, and RustCrypto `sha3` refs. This is a static match of current small-set inputs only; it does not verify generator execution, full-mode inputs, output semantics, legal rights, or cryptographic security. See [the Framework generated-vector provenance audit](https://github.com/Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework/blob/main/docs/crypto-notes/generated-vector-provenance-audit.md).

## Shared Framework schema

FSA must emit/consume the canonical Framework schema v1.0.0 at [`schemas/crypto-research-artifact.schema.json`](https://github.com/Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework/blob/main/schemas/crypto-research-artifact.schema.json), not define a competing provenance shape. Validate records and fixtures offline; schema validity is structural evidence only. Missing license or technical evidence remains unknown and must not be promoted to pass. The minimal fixture is metadata-only and link-only.
