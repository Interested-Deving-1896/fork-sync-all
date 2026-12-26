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
