# Store Federation Contract (v1)

Status: proposed contract; implementation is tracked by FSA #1216, KPort #66, BDFS #173 and FSA #1197.

## 1. Purpose

Define how FSA, BDFS and KPort cooperate to resolve source repositories, build native packages, store immutable artifacts and publish a trustworthy catalog. The design separates the control/catalog plane from the artifact data plane and preserves each project's domain authority.

This contract is additive. It does not replace FSA's Agnostic Git Platform Connector (#1149), repository inventory, engine/workflow registries, BDFS package/environment contract (#149; PR #171), KPort's multi-target packaging (#48), Android backend (#56), or Source-to-BDFS adapter (#57).

## 2. Ownership

| Component | Owns | Must not become |
|---|---|---|
| Agnostic Git Repo Store | Provider-neutral source references, immutable commit/tree resolution, source identity and provenance links; reuse FSA connector and repository inventory | A second forge API connector or duplicate repository registry |
| FSA-Store | Catalog/index of release candidates, artifact manifests, provenance, verification evidence, compatibility declarations, promotion state and storage references | Canonical binary/blob storage, package manager, or authorization authority |
| BDFS-Store | Immutable content-addressed source snapshots, BDFS packages, DwarFS/rootfs artifacts, manifests and evidence; storage adapters, integrity and retention lifecycle | A generic Git forge connector or replacement for native package managers |
| KPort | Native package recipes/backends, target OS/distribution, ABI/libc/toolchain and dependency resolution, package metadata and package validation | A second BDFS artifact store or FSA orchestration/authorization plane |
| FSA orchestration | Provider discovery, policy-gated workflow coordination, provenance linking, CI evidence, catalog reconciliation and cross-project lifecycle | A duplicate scheduler, registry, or storage backend |

FSA owns the catalog view and workflow coordination. BDFS owns bytes and filesystem/artifact lifecycle. KPort owns native package semantics.

## 3. Artifact identity and manifest linkage

Mutable branch names and tags are aliases, not immutable identities. Every source-derived artifact must retain:

- canonical forge/instance and repository identity;
- exact source commit and tree digest, including pinned submodule/subtree inputs;
- recipe/profile revision and digest;
- builder, toolchain, SDK and target profile versions;
- artifact kind, package ecosystem/format, target OS/distribution/release, architecture, ABI and runtime constraints;
- output filename, byte size and cryptographic digest;
- license/attribution, SBOM and provenance references;
- distinct build, package-validation, install-test, runtime-test, hardware-test, signing/notarization and publication evidence.

The BDFS package manifest is authoritative for BDFS artifact content and integrity. FSA catalog entries reference its immutable manifest digest and storage locator; they must not copy mutable facts and silently become a competing source of truth. KPort contributes package-target qualification and package metadata.

## 4. Native package formats

The requested formats are separate target backends, not extension conversions:

| Format | Target | Primary qualification owner | Important distinction |
|---|---|---|---|
| APK | Android | KPort | Android APK is not Chimera Linux APKv3; AAB is a separate target |
| EXE | Windows | KPort | Define installer vs portable executable semantics |
| MSI | Windows | KPort | Windows Installer product/upgrade/rollback metadata |
| DMG | macOS | KPort | Disk-image distribution container and app-bundle validation |
| PKG | macOS | KPort | Installer payload, package identity and receipts |
| DEB | Debian-family Linux | KPort | Native Debian packaging and distro-specific dependencies |
| RPM | RPM-family Linux | KPort | Native spec/buildroot/macros and distro-specific dependencies |
| AppImage | Portable Linux | KPort | Bundled runtime baseline; not a substitute for DEB/RPM |

BDFS may store and verify any of these outputs, but BDFS core does not claim to generate all of them. A DwarFS image, Btrfs snapshot, rootfs or workspace image is a BDFS artifact class, not an APK/EXE/MSI/DMG/PKG/DEB/RPM/AppImage installer. Flatpak, Snap, AAB/AAR, FreeBSD packages, Gentoo ebuilds, Chimera APKv3, OCI and DwarFS remain distinct artifact types.

## 5. Logical interfaces

The first implementation should expose versioned, mockable interfaces with read-only operations before mutation:

### Source resolution (FSA)

- `source.resolve(ref)` → canonical repository identity, immutable commit/tree, license/provenance and dependency pins.
- `source.inspect(identity)` → repository classification and evidence; unknown classifications remain unknown.

### BDFS artifact interface

- `artifact.inspect(id|manifest_digest)`
- `artifact.verify(id|manifest_digest)`
- `artifact.put(verified_payload, manifest)` → immutable artifact ID and digest (write is separately authorized).
- `artifact.get(id|digest)` → bytes plus manifest and integrity result.
- `artifact.capabilities()` → supported storage, integrity, retention and retrieval features.

### KPort package interface

- `package.plan(source_or_bdfs_manifest, target_profile, format)`
- `package.build(plan)` → output plus package manifest and build evidence (isolated worker only).
- `package.validate(output, target_profile)` → package-format and dependency validation evidence.

### FSA catalog interface

- `catalog.register(immutable_manifest_reference, evidence)`
- `catalog.resolve(query)`
- `catalog.reconcile(scope)` → proposed changes and drift report; no implicit promotion.
- `catalog.health(store_id)` → freshness, availability, replication and verified-retrieval evidence.

These are logical contract names, not a claim that HTTP endpoints or production services already exist. Actual transport (CLI, local socket, HTTP, object-store API) must be selected and versioned by the owning project.

## 6. Store and release lifecycle

Use explicit states and keep them separate:

1. discovered → source-pinned → recipe-resolved → planned;
2. building → built → package-validated;
3. install-tested → runtime-tested → hardware-tested (only where actually performed);
4. stored → integrity-verified → catalogued;
5. release-candidate → approved-for-promotion → published (only after separate authorization).

A store being reachable does not prove an artifact is intact. A digest match does not prove a package installs. A successful build does not prove runtime compatibility. A catalog entry does not prove publication.

Replication/mirror continuity, retention, cache state, quota/cost, durability and retrieval availability are separate evidence dimensions. Retention and garbage collection begin as proposal-only operations.

## 7. Workflow group proposal

Add one **Store & Artifact Distribution** group to the canonical FSA workflow registry when concrete workflows are implemented. Initial workflow candidates:

- source-resolve-and-pin (read-only);
- artifact-manifest-validate;
- bdfs-artifact-verify;
- package-target-plan;
- catalog-reconcile (dry-run by default);
- store-health-and-replica-report;
- artifact-promotion (protected, disabled until explicitly authorized).

Do not add empty or speculative workflow entries merely to make the group appear complete. Reuse existing BDFS packaging workflows and KPort target workflows rather than creating parallel build pipelines.

## 8. Security and trust boundaries

- Treat repository content, recipes, manifests, archives and imported artifacts as untrusted until validated.
- Never execute repository-provided build scripts in a controller process or with ambient credentials.
- Build in disposable, least-privileged, resource-bounded workers with declared input/output roots.
- Reject path traversal, symlink escapes, unsafe archive entries, unexpected device nodes, duplicate identities and digest mismatches.
- Keep signing, notarization, publishing, deployment, host installation, privileged mounts, mirror propagation, retention deletion and garbage collection outside the default workflow.
- Do not place credentials or signing material in artifact manifests or untrusted build jobs.
- Mutating actions must pass through FSA's existing Global Authorization Gate and Self-Operation lifecycle. This contract does not grant authorization.

## 9. Delivery order

1. Complete BDFS package/environment contract validation and repair/understand baseline CI failures.
2. Implement FSA read-only source resolution/classification and deterministic package plans under #1197.
3. Implement BDFS artifact manifest validation and mockable store interface under #149/#173.
4. Implement KPort format capability declarations and plan/validate fixtures under #48/#56/#57/#66.
5. Prove one non-publishing Linux path end-to-end: pinned source → BDFS manifest → KPort package plan/build → package validation → BDFS immutable storage → FSA catalog reference.
6. Expand format backends independently on native or explicitly supported builders.
7. Add signing, promotion, publication, replication writes and deployment only through separate authorization and qualification gates.

## 10. Acceptance criteria

- All three projects consume versioned contracts without duplicating source registries, package managers, blob stores or authorization.
- A source ref resolves to an immutable commit/tree.
- A verified BDFS manifest can be consumed by KPort to produce a deterministic target-specific plan.
- At least one native package backend produces a non-publishing fixture whose package metadata and digest validate.
- The output is stored immutably in BDFS and indexed by FSA using its manifest digest.
- Catalog evidence distinguishes build, package validation, install, runtime, hardware, signing and publication.
- Tests cover unsupported target/format, ABI mismatch, stale/missing provenance, tampering, partial storage failure, duplicate aliases and unavailable replicas.
- Existing FSA, BDFS and KPort workflows remain functional; no publishing, signing, installation, deployment or mirror writes are enabled by this contract.
