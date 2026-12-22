# Agnostic source-consumption and source-tree assembly engines

**Status:** first offline contract and deterministic planning implementation.
No network fetcher, credential adapter, Git mutation, repository write, or
automatic source redistribution is enabled.

## Purpose and pipeline position

FSA now has two distinct, composable engine contracts:

`Agnostic Reproducible Source-Consumption Engine` produces a normalized,
immutable source lock and evidence plan. The
`Agnostic Source-Tree Assembly Engine` consumes that lock plus a target layout
contract and produces a deterministic assembly plan.

```text
source declarations
      |
      v
source-consumption engine
  - validate source identity and immutable commit
  - require SHA-256 source snapshot digest
  - preserve observed ref and license state
  - normalize and deterministically lock inputs
      |
      v
reproducible source lock
      |
      v
source-tree assembly engine
  - resolve only locked source IDs
  - apply explicit destination/layout contract
  - order integrations deterministically
  - reject path traversal and destination collisions
  - preserve include/exclude and overlay intent
      |
      v
reviewable assembly plan
      |
      v
future separately gated materializer
```

The engines are provider-, language-, operating-system-, and repository-layout-
agnostic at the contract level. Git is the initial source transport. A future
adapter may support other source systems without changing the lock or assembly
semantics.

## Source-consumption contract

Schema: `schema/source-lock.schema.json`. Example:
`config/source-lock.example.json`.

Every source records:
- stable source ID and VCS type;
- canonical HTTPS source URL;
- observed branch/tag/ref for traceability;
- full immutable Git commit object ID (40-character SHA-1 or 64-character
  SHA-256 object ID);
- SHA-256 digest of the normalized source snapshot;
- explicit license state and optional license expression.

A branch or tag is not a reproducible pin by itself. The full commit and source
snapshot digest are required. The digest definition and archive normalization
must be fixed by the future materializer before comparing snapshots across
providers. Unknown or restricted license state is retained as a gate; it is
never interpreted as permission to redistribute.

## Source-tree assembly contract

Schema: `schema/source-assembly.schema.json`. Example:
`config/source-assembly.example.json`.

Each assembly entry references a source ID from the lock and declares:
- safe relative destination path;
- unique deterministic order;
- integration mode: `snapshot`, `subtree`, `submodule`, or `overlay`;
- optional include/exclude globs;
- explicit overlay base where applicable.

The target declares repository, branch, and layout contract (for example
`fsa-managed`, `fsa-mirrored`, `fsa-imported`, or
`fsa-template-consumer`). Conflicting destinations fail closed by default;
`manual_review` is the only alternative. There is no implicit source-wins,
destination-wins, or last-writer-wins behavior.

## Orchestration and downstream hand-offs

These engines provide the source-input and composition stages; they do not
replace FSA's Full Pipeline Flush or independently declare the wider pipeline
complete. The intended gated hand-off is:

1. FSA Full Pipeline Flush completes and its required evidence/checks are
   reviewed.
2. The source-consumption engine emits the immutable, digest-bound Git source
   lock.
3. Language-specific transformations (including the planned
   `Git-Source-To-Rust` / `Rust-Git-Source` stage) consume only that locked
   input and produce their own provenance-linked output.
4. The source-tree assembly engine composes approved source or transformed
   outputs under the target layout contract.
5. BDFS Blended Namespace Git-Source may consume the assembled result only
   after the preceding gates and provenance checks pass.

This document does not dispatch Full Pipeline Flush, activate downstream
transforms, or authorize BDFS imports. Those remain separate execution stages
with their own evidence and authorization boundaries.

## Offline use

```sh
python3 scripts/source-pipeline.py consume config/source-lock.example.json
python3 scripts/source-pipeline.py assemble \
  config/source-lock.example.json config/source-assembly.example.json
```

Both commands are standard-library-only. They validate and emit deterministic
JSON plans. They do not contact providers, resolve credentials, download
source, materialize trees, or mutate Git repositories.

## Safety and reproducibility boundaries

- Source commit identity and source snapshot digest are distinct evidence.
- Credentials must never appear in manifests; future adapters use protected
  secret references and narrowly scoped read permissions.
- Provider responses, archives, and source build scripts are untrusted input.
- License/provenance review is a mandatory pre-materialization gate.
- Assembly order, layout, filtering, and conflict behavior must be explicit.
- Git submodule pointers, subtree history, and copied snapshots are different
  integration modes and must not be silently substituted for one another.
- A successful plan is not proof that sources were fetched, verified, or built.
- All current plans explicitly disable network access and repository writes.

## Delivery stages

1. **Implemented here:** schemas, offline validators, deterministic lock and
   assembly plans, fixtures, and adversarial unit tests.
2. **Next:** read-only source acquisition adapters, archive normalization,
   SHA-256 snapshot calculation, signature/attestation verification, and
   pagination/completeness evidence.
3. **Then:** isolated worktree materialization on a dedicated branch, with
   generated diff, provenance inventory, and PR-only output.
4. **Later:** optional full-history subtree and submodule materializers, conflict
   review, rollback, and provider-specific adapters.
5. **Not enabled:** direct pushes to target default branches, automatic merges,
   mirror propagation, releases, deployments, or credential rotation.

The engines are deliberately separate from existing import, mirror, subtree,
and monorepo workflows. Those workflows can write to live repositories and
must not be treated as safe assembly backends until they expose equivalent
immutable inputs, deterministic dry-run parity, isolated branch output, and
approval gates.
