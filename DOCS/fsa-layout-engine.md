# FSA Layout Engine

The FSA Layout Engine is the authoritative layout-contract consumer and validator
for the Fork-Sync-All ecosystem. FSA as vendor owns and versions the contract;
FSA-API, registered imports, template consumers, and mirror instances consume it.

## Responsibilities

- Publish the canonical repository layout and its versioned component manifest.
- Inspect a repository as a source, mirror, or consumer without assuming every
  role contains every source-only component.
- Validate required components and report optional components as warnings.
- Reject unsafe manifest paths and duplicate component identities.
- Provide machine-readable JSON output for FSA-API and automation integrations.
- Define safety constraints for protected mirrors and consumer-owned files.

The first implementation is deliberately read-only. It does not create, move,
delete, overwrite, or migrate repository content. Layout migrations must be
separately planned, dry-run, reviewed, and explicitly approved.

## Contract ownership

| Surface | Owner | Contract |
|---|---|---|
| Canonical layout | FSA vendor | `config/fsa-layout.yml` |
| API discovery | FSA-API | Read-only layout inspection and validation |
| Imported repositories | Registered-imports | Validate role and report compatibility; no implicit rewrite |
| Template consumers | Template engine | Apply only declared profile paths and preserve protected files |
| Mirror chain | Mirror policy | Preserve canonical layout and enforce source-to-mirror direction |

## CLI

```bash
python3 scripts/fsa-layout-engine.py validate --role source
python3 scripts/fsa-layout-engine.py inspect --root /path/to/repository --role mirror --format json
python3 scripts/fsa-layout-engine.py validate --root /path/to/consumer --role consumer
```

Exit codes: 0 valid, 1 required layout component missing, 2 invalid manifest,
invalid role, or unreadable input.

## Compatibility

The current contract is schema 1.0 and layout 1.0.0. Compatibility is major-version
based. Unknown components are reported as warnings; missing required components
are errors. A repository is never auto-migrated merely because it fails validation.


## Permanent FSA vendor identity

The layout contract binds every FSA-governed repository relationship to the canonical vendor identity:

- Vendor ID: `fsa.vendor.fork-sync-all`
- Version: `1.0.0`
- Authority: `Interested-Deving-1896/fork-sync-all`
- Contract owner: FSA Vendor Interoperability issue #1205
- Relationship classes: `fsa_managed`, `fsa_mirrored`, `fsa_imported`, and `fsa_template_consumer`

This is an immutable identity/provenance binding, not a transfer of upstream ownership, a GitHub App installation grant, or a permission grant. Imported repositories retain upstream ownership and source provenance; mirrors retain directional source authority; template consumers retain consumer-owned files and explicit propagation exclusions. Relationship classification must be backed by the relevant FSA registry/policy and evidence, not inferred from names or repository markers.

The shared GitHub App candidate profile in PR #1431 binds to this same vendor ID and requires independently selected, owner-approved, per-installation repository attestations. An FSA vendor identity or layout validation result never authorizes a privileged operation; #1011 remains the sole authorization authority.

## Vendor interoperability binding

Vendor operations consume the canonical layout identity rather than inventing a
second repository classification. Each operation must bind to the permanent
FSA vendor ID `fsa.vendor.fork-sync-all`, layout ID `fsa.repository`, the
layout schema/version, one of the four relationship classes, an explicit
component/path scope, and a reference to reviewed relationship evidence.
The corresponding operation contract is
`schema/vendor-operation.schema.json`; the directional mapping and policy
boundary are documented in
`DOCS/vendor-interoperability/architecture.md`.

The compatibility matrix is intentionally conservative:

| Relationship | Compatible vendor directions | Authority |
|---|---|---|
| `fsa_managed` | `to_vendor`, `serve_as_vendor` | `fsa_canonical` |
| `fsa_mirrored` | `to_vendor`, `serve_as_vendor` | `fsa_canonical` |
| `fsa_imported` | `from_vendor`, `serve_as_vendor` | `external_provider` |
| `fsa_template_consumer` | `to_vendor`, `serve_as_vendor` | `fsa_canonical` |

These are validation constraints, not grants. A relationship label never
authorizes a transfer, write, API read, mirror update, or publication. Provider
registration, object-level scope, provenance/license checks, approval, and
FSA #1011 authorization remain independently required. The first integration
is offline and dry-run only; it does not resolve evidence references or enable
provider transport.

## FHE-DTE capability integration boundary

FSA integrates with the **Filesystem Hierarchy Engine (FHE)** and
**Directory Tree Engine (DTE)** as a capability consumer and coordinator. It
does not reimplement filesystem policy, RootFS semantics, or directory-tree
operations.

- **FHE** models, selects, and validates where installed-system objects belong
  and which filesystem/distribution policy applies.
- **DTE** inventories, compares, validates, and plans safe generation or
  reconciliation of concrete repository and target filesystem trees.
- FHE and DTE remain distinct, cooperating, independently testable capabilities.
  DTE may consume FHE's expected-path and ownership policy; FHE does not depend
  on DTE internals.
- **BDFS owns the canonical FHE/DTE implementation and Linux adapters.** FSA
  consumes BDFS-published, versioned contracts and reports exact source
  revisions, capability support, validation outcomes, and evidence.
- FSA #1168 remains the sole engine/capability registry, #1175 remains the
  sole engine-to-workflow binding owner, and #1011 remains the sole global
  authorization authority. FHE/DTE registration and workflow bindings remain
  pending until those owners accept the relevant contracts.

The integration must keep four different domains separate:

1. **FSA repository/vendor layout** — Git repository roles, component paths,
   relationship authority, ownership, exclusions, and vendor interoperability.
2. **Installed RootFS hierarchy** — target operating-system paths, FHS
   compatibility, distribution-specific policy, package ownership, permissions,
   symlinks, and mount boundaries (FHE).
3. **Concrete directory trees** — repository or staged-target inventory,
   expected-versus-actual comparison, safe path validation, deterministic
   plans, and disposable-root staging (DTE).
4. **BTRFS storage topology** — subvolumes, snapshots, DwarFS images, and
   storage lifecycle; this remains a separate BDFS model and adapter.

A Git path is not automatically an installed-system path, and an FSA vendor
relationship is not an FHS policy decision. FSA's existing repository layout
manifest and validator must not be repurposed as a RootFS profile or DTE
inventory schema.

### Capability families

The BDFS-owned shared contracts may expose these specializations to FSA:

| Capability family | Scope | Initial support posture |
|---|---|---|
| Generic FHE | FHS compatibility, RootFS profiles, path ownership, permissions, symlink/mount expectations, install destinations | Consume only versioned BDFS profiles and evidence |
| Generic DTE | Deterministic inventory, tree comparison, metadata validation, dry-run plans, staging and rollback metadata | Read-only by default; writes only to disposable explicit staging roots |
| Linux Kernel FHE/DTE | Kernel source/build/output layouts, architecture/configuration profiles, modules, headers, patches, Kbuild metadata and artifacts | Validate and inventory; build/install/boot work remains with kernel lifecycle owners |
| Linux Distribution FHE/DTE | Distribution source/build/package/repository/image composition and staged RootFS trees | Debian, Devuan and Ubuntu profiles only when exact release/architecture fixtures and evidence exist |

Other distribution families, kernel families, releases, architectures, and
deployment modes must be reported as unsupported, pending, unknown, or
not-tested until dedicated adapters and fixtures demonstrate support. Do not
infer support from a kernel or distribution version alone.

### Integration and safety rules

- Resolve FHE/DTE ownership, schema versions, implementation revisions,
  dependencies, interfaces, safety classes, and evidence requirements from
  BDFS and the accepted FSA registry/binding contracts. Do not invent a second
  FSA engine registry or workflow binding catalogue.
- Keep FSA repository-layout validation separate from BDFS RootFS and tree
  validation. Cross-domain plans must identify which engine owns each check.
- Use fixture-backed offline contract tests and read-only/dry-run planning.
  Report supported, unsupported, degraded, pending, blocked, unknown, stale,
  skipped, and not-tested states distinctly.
- DTE generation or reconciliation tests must use disposable fixture trees and
  explicit staging roots; never default a write target to the host root.
- No writes to host `/`, `/usr`, `/etc`, `/boot`, EFI/NVRAM, mounted
  production RootFS trees, live BTRFS subvolumes, or production repository trees.
- No package installation, kernel build/install, module loading, initramfs or
  bootloader changes, reboot/kexec, live provider operation, workflow dispatch,
  mirror propagation, release, deployment, or production activation is implied.
- A successful inventory or validation result is not authorization to mutate
  a tree. Any future write must be separately planned, reviewed, authorized at
  the final writer boundary by #1011, and independently verified.

### Verified upstream implementation snapshot

The BDFS default branch currently contains the first executable FHE/DTE slice:

- Versioned JSON Schemas for generic RootFS hierarchy profiles and directory-tree
  manifests, plus Linux Kernel and Linux Distribution profile schemas.
- A deterministic, read-only DTE inventory CLI that hashes regular files,
  records symlinks without following them, rejects unsafe relative path
  components, and avoids crossing filesystem-device boundaries.
- FHE/distribution/kernel/tree manifest validation through the BDFS validator.
- A deterministic expected-versus-actual tree diff/plan CLI. Its output is
  explicitly `plan_only: true` and `executable: false`; it does not apply
  operations to a target.
- A BDFS FHE-DTE Contracts workflow that runs unit tests, validates profile
  fixtures, and inventories the repository into a disposable manifest.
- An initial Debian 12 amd64 minimal RootFS fixture and matching distribution
  profile fixture.

This is a real implementation foundation, but not a completed operational
engine suite. The inspected BDFS profiles do not yet establish tested Devuan or
Ubuntu release/architecture coverage, and the kernel schema is not evidence of
a supported kernel family. The current diff-plan tool is non-executable;
staged apply, rollback execution, package/image integration, broader profile
coverage, and kernel Kbuild qualification remain separate implementation and
acceptance work.

### FSA registration and workflow status

FSA issue #1168 remains open and owns the canonical domain-engine manifest.
The versioned manifest/schema candidate is now present on FSA `main` through
the current-main reconstruction merged via PR #1780. However, #1168 has not
formally accepted the registry contract or inventory. In the inspected FSA
`main` snapshot `b5872db06afdc8e2643ac28a95427f7eb13db18f`, all 15 engine
records remain lifecycle `pending`, and FHE/DTE are not registered entries.
FSA #1175 remains open and owns engine-to-workflow bindings; no accepted FSA
operational binding for FHE/DTE exists. This integration is therefore
documented and tracked, but remains pending. Do not create a second registry
or infer an operational binding from BDFS's own CI workflow.

The next FSA implementation step is to extend the accepted #1168/#1175
contracts after their owners' schemas and paths are authoritative, then add
fixture-backed offline validation of the BDFS contract revision and its
declared support states. Until then, report FHE/DTE as integration-pending in
FSA rather than operational.

Tracking: FSA issue #1741 coordinates this integration with BDFS FHE/DTE
implementation issue #160 and the existing FSA directory-operation proposal
#1630. This section defines the intended integration boundary; it does not
claim that FHE/DTE are registered, workflow-bound, or production-operational.


#### Immutable upstream source pin and interface inventory

The upstream evidence above is pinned to BDFS `main` commit
`7e38f8ab69b4bf7f010f5d03a8be1f260a7b3fd2` (tree
`e8f6a7d07f372d739ba91539943eb254a361b7ea`), inspected on 2026-12-27.
This pin is the source snapshot for the following interfaces; future BDFS
changes must be re-audited and pinned to a new immutable revision rather than
silently inheriting the moving `main` reference.

| Interface | Exact upstream path | Contract / observed behavior |
|---|---|---|
| Generic FHE RootFS profile | `schemas/bdfs/filesystem-hierarchy-profile.schema.json` | JSON Schema Draft 2020-12; `schema_version: 1.0`; installed RootFS policy only |
| Generic DTE tree manifest | `schemas/bdfs/directory-tree-manifest.schema.json` | JSON Schema Draft 2020-12; `schema_version: 1.0`; relative paths and typed entries |
| Linux Distribution profile | `schemas/bdfs/linux-distribution-profile.schema.json` | Distribution/release/architecture/package and staging metadata |
| Linux Kernel profile | `schemas/bdfs/linux-kernel-profile.schema.json` | Kernel profile contract; schema presence is not a qualified kernel support claim |
| Read-only inventory | `scripts/bdfs-tree-inventory.py` | Deterministic inventory; SHA-256 regular-file hashes; symlinks recorded, not followed; no cross-device traversal |
| Non-executable diff planner | `scripts/bdfs-tree-diff-plan.py` | Reads expected/actual manifests and emits a plan; no target apply operation |
| Schema/profile validator | `scripts/bdfs-validate-manifests.py` | Draft 2020-12 validation for filesystem, distribution, kernel and tree documents |
| BDFS contract CI | `.github/workflows/fhe-dte.yml` | Read-only repository permissions; unit tests, profile validation, disposable inventory output |

The schema files and scripts were read from the pinned commit above. The
inventory CLI's output file is an explicit caller-selected output path; FSA
must direct any generated output to a disposable workspace and must never
supply a host or production RootFS destination. The diff planner is not an
executor. No FSA workflow binding is inferred from BDFS's own contract CI.
