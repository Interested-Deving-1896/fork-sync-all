# GitHub-Store and BDFS Integration Contract

**Status:** Architecture and contract proposal; no catalog backend, entitlement system, or client mount implementation is implied.

This document connects the existing Fork-Sync-All (FSA), BTRFS+DwarFS Framework (BDFS), and GitHub-Store repositories without replacing their current responsibilities.

## Verified repository roles

| Project | Current responsibility | Integration responsibility |
|---|---|---|
| FSA | Multi-forge source discovery/sync, pinned source identity, workflow orchestration, CI and provenance | Discover/pin source; request BDFS recipe builds; collect evidence; prepare release metadata |
| BDFS | BTRFS/DwarFS filesystem framework, userspace CLI/daemon, filesystem and workspace integrations | Own package recipe, immutable package manifest, environment dependency and runtime contracts |
| GitHub-Store | Kotlin Multiplatform GitHub release discovery and platform-specific installer app | Discover GitHub Releases and expose compatible assets; optionally display BDFS metadata as download-only content |

GitHub-Store is an existing application, not a blank storefront service. Its current public-facing project description centers on discovering public GitHub repositories and release assets such as APK, EXE, MSI, DMG, PKG, DEB, RPM and AppImage. Its current desktop installer recognizes those platform formats; its Android installer recognizes APK. A BDFS `.dwarfs` image is not one of those installers.

## Source-of-truth boundaries

- FSA owns forge adapters, repository identity, immutable source commit resolution, CI orchestration, and workflow evidence.
- BDFS owns package recipe semantics, canonical source/package layout, package manifest semantics, environment dependencies, and filesystem/runtime behavior.
- GitHub-Store owns its app UI, release browsing, asset discovery, installer selection and platform-specific installation UX.
- GitHub Releases are the initial interoperability transport. Do not invent a GitHub-Store webhook/API server or write directly into its application database.
- No project should assume that a successful build authorizes signing, release publication, mirroring, deployment, entitlement grants, or host installation.

## Recommended data flow

1. FSA discovers a repository through its origin/provider adapters and resolves branch/tag input to a full commit SHA.
2. FSA classifies the repository. An unknown or unsupported repository requires an explicit BDFS recipe; it is never automatically treated as packageable.
3. BDFS validates the recipe and owns the build/package/environment contract. FSA may orchestrate a disposable, least-privileged build but must not redefine BDFS package semantics.
4. BDFS emits an immutable package manifest with source commit, recipe digest, builder/toolchain, target OS/architecture/ABI, artifact digests, SBOM/license references and separate build/install/runtime/hardware evidence.
5. FSA collects the result and creates a release-candidate manifest that references the BDFS manifest by immutable URL and SHA-256 digest. The release-candidate record is an index, not a replacement for the BDFS package manifest.
6. A separately authorized release step may attach the artifacts and metadata to a GitHub Release. The existing GitHub-Store app can discover the release through its current GitHub API flow.
7. GitHub-Store may later render a BDFS artifact as a clearly labelled **download-only BDFS image** with verified metadata. It must not pass `.dwarfs` to Android/Desktop installer implementations.
8. A future BDFS-aware client can verify and mount images through BDFS-supported CLI/daemon APIs, with a separate privilege boundary and explicit local consent.

## Initial release metadata envelope

The envelope below is a transport/index record. It deliberately has no commercial tier or entitlement field because the current GitHub-Store application does not establish that business model.

```json
{
  "schema_version": "1.0.0",
  "event_id": "uuid",
  "created_at": "RFC3339 timestamp",
  "repository": {
    "forge": "github",
    "url": "https://github.com/owner/repository",
    "ref": "v1.0.0",
    "commit": "40-character-commit-sha"
  },
  "release": {
    "tag": "v1.0.0",
    "channel": "stable",
    "release_url": "https://github.com/owner/repository/releases/tag/v1.0.0"
  },
  "bdfs_manifest": {
    "url": "https://github.com/owner/repository/releases/download/v1.0.0/package-manifest.json",
    "sha256": "64-character-lowercase-sha256"
  },
  "artifacts": [
    {
      "name": "example.dwarfs",
      "format": "dwarfs",
      "architecture": "x86_64",
      "sha256": "64-character-lowercase-sha256",
      "size_bytes": 123456,
      "delivery": "download-only"
    }
  ],
  "verification": {
    "checksum": "passed",
    "signature": "not_run",
    "sbom": "available",
    "build": "passed",
    "install": "not_run",
    "runtime": "not_run",
    "hardware": "not_run"
  }
}
```

This example is illustrative. A production schema must validate UUID, RFC3339 timestamps, full commit IDs, digest formats, artifact size, manifest URL, evidence states and mirror provenance. Do not treat the example placeholders as valid values.

## Event model

FSA can use internal, idempotent events to coordinate its workflows:

| Event | Producer | Consumer | Required meaning |
|---|---|---|---|
| `source.revision.pinned` | FSA origin/source adapter | FSA build planner | Repository ref resolved to immutable commit and dependency set |
| `package.plan.validated` | BDFS contract validator | FSA build planner | Recipe and target plan passed policy checks |
| `package.build.completed` | BDFS build adapter | FSA evidence collector | Build result and package manifest available |
| `artifact.integrity.verified` | FSA/BDFS verification stage | Release-candidate planner | Artifact digest and manifest reference verified |
| `release.candidate.prepared` | FSA release planner | Protected release gate | Candidate metadata ready; not yet published |
| `release.published` | Explicit release workflow | GitHub-Store discovery | Public GitHub Release is available to the existing app |
| `client.rollback.reported` | Future BDFS-aware client | Maintainer review/reporting | Optional, consent-based diagnostic; not a remote control command |

Every event consumer must deduplicate by `event_id`, validate schema version, verify provenance and record a durable outcome. Events are notifications, not authorization tokens.

## State models

### Release/catalog state

`DISCOVERED → SOURCE_PINNED → RECIPE_VALIDATED → BUILDING → ARTIFACT_VERIFIED → RELEASE_CANDIDATE → PUBLISHED`

Failure states include `UNSUPPORTED`, `QUARANTINED`, `BUILD_FAILED` and `VERIFICATION_FAILED`. Promotion to `PUBLISHED` is a separate protected action. Mirror health can annotate an artifact endpoint but cannot silently change its source identity.

### BDFS client state

`RESOLVED → FETCHING → VERIFYING → COMPATIBILITY_CHECKED → STAGED → ACTIVE`

Failure recovery uses `FAILED → ROLLING_BACK → ROLLED_BACK_PINNED` only where BDFS has verified mount and snapshot semantics for that target. A client must never mount a hash-mismatched or untrusted artifact. A non-reversible state migration requires a pre-migration recovery point and explicit approval.

## Required safeguards and corrections to the source proposal

1. **No commercial tiers by assumption.** Sponsorship, paid access, org entitlements and priority runner SLAs are future optional business features, not current GitHub-Store behavior.
2. **No assumed webhook receiver.** The existing app is a client that discovers GitHub Releases; GitHub Releases and immutable metadata assets are the first transport.
3. **No direct installer path for `.dwarfs`.** Treat it as download-only until a BDFS-aware client is designed and tested.
4. **No signature downgrade.** The earlier sample used `require_signature: false`; production stable policy should require an authenticated signature/attestation or explicitly label the artifact unsigned and block protected promotion.
5. **No unsafe state-file sourcing.** The earlier Bash sample used `source "$STATE_FILE"`. Runtime state must be parsed as data, not executed as shell code.
6. **No claimed atomic activation from `ln -sfn` alone.** Validate mount readiness, filesystem identity, previous pointer, and crash consistency; use BDFS's supported API rather than an independent mount implementation.
7. **No fabricated compatibility.** Build, install, runtime and hardware support are separate evidence levels. An artifact extension or schema-valid manifest is not runtime qualification.
8. **No tier or token values in build jobs.** Build steps are untrusted and must be isolated, credential-free by default and resource-bounded.

## Workflow groups and engine capabilities

These are the proposed additions; they should enter generated workflow-group documentation only when actual workflows exist.

### FSA: Store and Artifact Distribution

- **BDFS Repository Packaging Engine** — tracked by [FSA #1197](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1197); discovers/pins sources, resolves BDFS recipes and coordinates isolated builds.
- **Artifact Manifest and Provenance Engine** — binds BDFS package manifests, checksums, SBOMs, licenses, source commits and evidence.
- **Release Candidate and Promotion Engine** — prepares a release candidate and keeps publication behind an explicit protected gate.
- **Catalog/Store Adapter** — publishes metadata through GitHub Releases first; provider-specific adapters remain replaceable.
- **Mirror Continuity Evidence Engine** — reports endpoint health and verified mirror identity without rewriting source provenance.

### BDFS: Package and Runtime Delivery

- **Package Recipe Validation Engine** — validates declarative recipes and rejects unsafe paths, dependencies and unsupported targets.
- **Package Manifest Engine** — emits immutable digest-addressed package metadata and evidence.
- **Environment Dependency Resolver** — resolves exact package versions and manifest digests against target architecture/ABI.
- **Artifact Verification Engine** — verifies digests, signatures/attestations, SBOM and compatibility before activation.
- **BDFS Store Client Adapter** — optional CLI/client integration; delegates mount and CoW lifecycle to supported BDFS APIs.
- **Rollback and Recovery Engine** — snapshots state, tracks known-good versions, pins failures and records recovery evidence.

### GitHub-Store: App-side capabilities

- **BDFS Artifact Metadata Presenter** — identifies `.dwarfs` assets without treating them as installable app packages.
- **Verified Download Handoff** — shows checksum/signature/evidence status and hands the artifact to a user-selected BDFS client when one is configured.
- **Compatibility Disclosure** — presents OS, architecture, ABI and required BDFS/FUSE capabilities without making unsupported install claims.

## Sequencing and acceptance gates

1. Land and validate the BDFS-owned package/environment schemas first (BDFS #149).
2. Implement FSA's read-only source classification and dry-run package plan (FSA #1197).
3. Build synthetic fixtures in a disposable runner; test path traversal, symlink escape, duplicate versions, missing recipes, unsupported targets and reproducibility drift.
4. Emit and verify package manifests, SBOMs, license notices, checksums and provenance.
5. Add release-candidate metadata and a protected publication workflow, initially disabled by default.
6. Add GitHub-Store metadata presentation as a download-only extension, preserving current Android/Desktop installer behavior.
7. Only after a separate BDFS client qualification should mounting, privileged operations, rollback automation or telemetry be enabled.

No stage should trigger downstream mirror propagation, protected branch writes, signing, public release, deployment or host installation unless its own authorization gate is satisfied.### Required safeguards and corrections to the source proposal

6. **No claimed atomic activation from `ln -sfn` alone.** Validate mount readiness, filesystem identity, previous pointer, and crash consistency; use BDFS's supported API rather than an independent mount implementation.
7. **The supplied sample script does not implement its claimed CoW overlay.** It creates a Btrfs subvolume but never attaches it as the writable layer; the DwarFS path is mounted separately and only a symlink is activated. It also checks symlink existence rather than application health, does not consistently route DwarFS-command failures through rollback, and has no mount lock or complete cleanup protocol. Treat it as a sketch, not a runnable installer.
8. **Validate all path and identity inputs.** Package slug, version, architecture, URL scheme/host, artifact filename and mountpoint must be constrained before constructing filesystem paths or invoking external commands. Reject traversal, symlink escapes and unexpected URL schemes.
9. **No signature downgrade.** The earlier sample used `require_signature: false`; production stable policy should require an authenticated signature/attestation or explicitly label the artifact unsigned and block protected promotion.
10. **No fabricated compatibility.** Build, install, runtime and hardware support are separate evidence levels. An artifact extension or schema-valid manifest is not runtime qualification.
11. **No tier or token values in build jobs.** Build steps are untrusted and must be isolated, credential-free by default and resource-bounded.

## Workflow groups and engine capabilities

These are the proposed additions; they should enter generated workflow-group documentation only when actual workflows exist.

### FSA: Store and Artifact Distribution

- **BDFS Repository Packaging Engine** — tracked by [FSA #1197](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1197); discovers/pins sources, resolves BDFS recipes and coordinates isolated builds.
- **Artifact Manifest and Provenance Engine** — binds BDFS package manifests, checksums, SBOMs, licenses, source commits and evidence.
- **Release Candidate and Promotion Engine** — prepares a release candidate and keeps publication behind an explicit protected gate.
- **Catalog/Store Adapter** — publishes metadata through GitHub Releases first; provider-specific adapters remain replaceable.
- **Mirror Continuity Evidence Engine** — reports endpoint health and verified mirror identity without rewriting source provenance.

### BDFS: Package and Runtime Delivery

- **Package Recipe Validation Engine** — validates declarative recipes and rejects unsafe paths, dependencies and unsupported targets.
- **Package Manifest Engine** — emits immutable digest-addressed package metadata and evidence.
- **Environment Dependency Resolver** — resolves exact package versions and manifest digests against target architecture/ABI.
- **Artifact Verification Engine** — verifies digests, signatures/attestations, SBOM and compatibility before activation.
- **BDFS Store Client Adapter** — optional CLI/client integration; delegates mount and CoW lifecycle to supported BDFS APIs.
- **Rollback and Recovery Engine** — snapshots state, tracks known-good versions, pins failures and records recovery evidence.

### GitHub-Store: App-side capabilities

- **BDFS Artifact Metadata Presenter** — identifies `.dwarfs` assets without treating them as installable app packages.
- **Verified Download Handoff** — shows checksum/signature/evidence status and hands the artifact to a user-selected BDFS client when one is configured.
- **Compatibility Disclosure** — presents OS, architecture, ABI and required BDFS/FUSE capabilities without making unsupported install claims.

## Sequencing and acceptance gates

1. Land and validate the BDFS-owned package/environment schemas first (BDFS #149).
2. Implement FSA's read-only source classification and dry-run package plan (FSA #1197).
3. Build synthetic fixtures in a disposable runner; test path traversal, symlink escape, duplicate versions, missing recipes, unsupported targets and reproducibility drift.
4. Emit and verify package manifests, SBOMs, license notices, checksums and provenance.
5. Add release-candidate metadata and a protected publication workflow, initially disabled by default.
6. Add GitHub-Store metadata presentation as a download-only extension, preserving current Android/Desktop installer behavior.
7. Only after a separate BDFS client qualification should mounting, privileged operations, rollback automation or telemetry be enabled.

No stage should trigger downstream mirror propagation, protected branch writes, signing, public release, deployment or host installation unless its own authorization gate is satisfied.
