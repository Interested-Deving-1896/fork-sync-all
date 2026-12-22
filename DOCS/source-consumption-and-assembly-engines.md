# Agnostic source-consumption and source-tree assembly engines

**Status:** offline contracts, deterministic planning, and a local archive
snapshot-digest normalizer. No provider fetcher, credential adapter, Git
mutation, repository write, or automatic source redistribution is enabled.

## Purpose and pipeline position

FSA now has two distinct, composable engine contracts:

- **Agnostic Reproducible Source-Consumption Engine** validates and normalizes
  immutable source locks and evidence.
- **Agnostic Source-Tree Assembly Engine** consumes that lock plus a target
  layout contract and produces a deterministic assembly plan.
- **Source Archive Digest Normalizer** computes an independent digest from a
  locally supplied gzip tar archive without extracting files or executing
  source content.

```text
source declarations
      |
      v
source-consumption engine
  - validate source identity and immutable commit
  - require SHA-256 source snapshot digest
  - preserve observed ref and license state
      |
      v
read-only acquisition (future provider adapter)
      |
      v
untrusted source archive
      |
      v
archive digest normalizer
  - hash sorted normalized paths and file bytes
  - ignore archive metadata and .git internals
  - reject links, special files, unsafe/duplicate paths
  - enforce file-count and uncompressed-byte limits
      |
      v
reproducible source lock with independently checked digest
      |
      v
source-tree assembly engine
  - resolve only locked source IDs
  - apply explicit destination/layout contract
  - order integrations deterministically
  - reject path traversal and destination collisions
      |
      v
reviewable assembly plan
      |
      v
future separately gated materializer
```

The engines are provider-, language-, operating-system-, and repository-layout-
agnostic at the contract level. Git is the initial source transport. A future
adapter may support other source systems without changing lock or assembly
semantics.

## Source-consumption contract

Schema: `schema/source-lock.schema.json`. Example:
`config/source-lock.example.json`.

Every source records a stable source ID and VCS type, canonical HTTPS source
URL, observed branch/tag/ref, full immutable Git commit object ID (40-character
SHA-1 or 64-character SHA-256), SHA-256 digest of the normalized source
snapshot, and explicit license state with optional license expression.

A branch or tag is not a reproducible pin by itself. The full commit and source
snapshot digest are required. Unknown or restricted license state is retained
as a gate; it is never interpreted as permission to redistribute.

## Archive normalization and digest

Implementation: `scripts/source-archive-digest.py`.

The normalizer reads a local gzip-compressed tar archive. It does not extract
files, follow links, execute build scripts, contact a provider, or write into a
repository. It hashes sorted UTF-8 relative paths and exact regular-file bytes
using a versioned domain separator. File modes, timestamps, ownership,
directory entries, and archive compression metadata do not affect the digest.
Any path containing a `.git` component is excluded. Symbolic links, hard links,
devices, FIFOs, unsafe paths, duplicate normalized paths, and configured
resource-limit overruns fail closed. Non-canonical path components (including repeated separators and dot segments) are rejected rather than silently rewritten. A single common top-level archive folder
may be removed with `--strip-root`.

Example:

```sh
python3 scripts/source-archive-digest.py upstream.tar.gz --strip-root
```

The emitted `digest` can be compared with the `source_digest` in a source
lock only when the producer used this exact `fsa-source-snapshot-v1`
normalization. Different archive layouts or normalization versions are not
interchangeable. The normalizer calculates a digest; it does not establish
that an archive came from the claimed repository or commit. Provider identity,
commit-to-archive correspondence, signatures/attestations, and completeness
must be verified independently by a future acquisition adapter.

## Source-tree assembly contract

Schema: `schema/source-assembly.schema.json`. Example:
`config/source-assembly.example.json`.

Each assembly entry references a source ID from the lock and declares a safe
relative destination path, unique deterministic order, integration mode
(`snapshot`, `subtree`, `submodule`, or `overlay`), optional include/exclude
globs, and explicit overlay base where applicable.

The target declares repository, branch, and layout contract (for example
`fsa-managed`, `fsa-mirrored`, `fsa-imported`, or
`fsa-template-consumer`). Conflicting destinations fail closed by default;
`manual_review` is the only alternative. There is no implicit source-wins,
destination-wins, or last-writer-wins behavior.

## Orchestration and downstream hand-offs

These engines provide source-input and composition stages; they do not replace
FSA's Full Pipeline Flush or independently declare the wider pipeline
complete. The intended gated hand-off is:

1. FSA Full Pipeline Flush completes and its required evidence/checks are
   reviewed.
2. Read-only acquisition obtains an immutable source archive and provider
   metadata.
3. The archive normalizer computes the source snapshot digest; commit identity,
   provider provenance, signature/attestation, and completeness are verified.
4. The source-consumption engine emits the immutable, digest-bound Git source
   lock.
5. Language-specific transformations (including planned
   `Git-Source-To-Rust` / `Rust-Git-Source`) consume only that locked input and
   produce provenance-linked output.
6. The source-tree assembly engine composes approved source or transformed
   outputs under the target layout contract.
7. BDFS Blended Namespace Git-Source may consume the assembled result only
   after preceding gates and provenance checks pass.

This implementation does not dispatch Full Pipeline Flush, activate downstream
transforms, or authorize BDFS imports.

## Offline use and validation

```sh
python3 scripts/source-pipeline.py consume config/source-lock.example.json
python3 scripts/source-pipeline.py assemble \
  config/source-lock.example.json config/source-assembly.example.json
python3 -m pytest -q tests/test_source_pipeline.py tests/test_source_archive_digest.py
```

The archive normalizer uses only the Python standard library. The dedicated
read-only GitHub Actions workflow runs adversarial tests and example-plan smoke
checks with `contents: read` and checkout credentials disabled.

## Safety and reproducibility boundaries

- Source commit identity, source snapshot digest, and provider provenance are
  distinct evidence.
- Credentials must never appear in manifests; future adapters use protected
  secret references and narrowly scoped read permissions.
- Provider responses, archives, and source build scripts are untrusted input.
- License/provenance review is a mandatory pre-materialization gate.
- Assembly order, layout, filtering, and conflict behavior must be explicit.
- Git submodule pointers, subtree history, and copied snapshots are different
  integration modes and must not be silently substituted.
- A successful digest is not proof of source authenticity or commit identity.
- A successful plan is not proof that sources were fetched, verified, or built.
- All current plans explicitly disable network access and repository writes.

## Delivery stages

1. **Implemented:** schemas, offline validators, deterministic lock and
   assembly plans, archive digest normalizer, fixtures, adversarial tests, and
   read-only CI.
2. **Next:** provider-specific read-only acquisition adapters, commit/archive
   correspondence, signatures/attestations, pagination, and completeness /
   freshness evidence.
3. **Then:** isolated worktree materialization on a dedicated branch, with
   generated diff, provenance inventory, and PR-only output.
4. **Later:** optional full-history subtree and submodule materializers,
   conflict review, rollback, and provider-specific adapters.
5. **Not enabled:** direct pushes to target default branches, automatic merges,
   mirror propagation, releases, deployments, or credential rotation.

Existing import, mirror, subtree, and monorepo workflows are not wired as
automatic assembly backends until they expose equivalent immutable inputs,
deterministic dry-run parity, isolated branch output, and approval gates.
