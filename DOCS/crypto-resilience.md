# Cryptographic resilience and agility

## First implementation milestone: static reference inventory

Run \`python scripts/crypto_inventory.py --root . --output crypto-inventory.json\` to build a local, read-only inventory from Git-tracked text files. It records algorithm/protocol identifiers, repository-relative paths, line numbers, and a static-reference classification. It does not retain source-line contents or line digests. When \`--output\` is used, only the JSON report file is written; repository content is not changed.

The report schema is \`schema/crypto-inventory.schema.json\`. A partial scan is reported as \`coverage.status: partial\` whenever paths are excluded or cannot be scanned. Key/certificate/credential paths, binary files, large files, symlinks, and non-UTF-8 content are excluded. No key material or source-line contents are emitted.

## Interpretation limits

A static reference is not proof that an algorithm is enabled, deployed, used at runtime, or implemented correctly. An empty result is not proof that a repository or product has no cryptographic dependencies. This first milestone does not inspect live services, kernel runtime state, firmware, hardware, certificates, private keys, binary artifacts, package metadata, or remote repositories. It does not test cryptographic strength or change algorithms.

## Planned follow-up capabilities

1. Revision-pinned cryptographic asset and dependency inventory, including package/build/runtime evidence from owning projects.
2. Cryptographic agility assessment with algorithm, protocol, key-size, signature, trust-anchor, and migration-dependency mapping.
3. Post-quantum migration planning using current NIST standards and deployment/vendor guidance, with explicit hybrid-transition and interoperability constraints.
4. Build, artifact, repository, module, boot, and update-signature provenance checks.
5. Continuous validation and evidence aggregation through the canonical FSA operation/evidence model and engine registry.

FSA owns cross-repository inventory, orchestration, policy and evidence aggregation. BDFS owns BDFS artifact/build semantics; KDE Neon Editions owns its package/repository/image trust path; each kernel project owns its kernel configuration, module-signing and build-provenance details. The inventory must consume those domain-owned contracts rather than redefining them.

No key generation, key rotation, signing, trust-store changes, package/repository publication, deployment, or live provider mutation is implemented or authorized by this milestone. #1011 remains the sole authorization authority.
