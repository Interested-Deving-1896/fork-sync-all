# FSA Layout Engine — Vendor subsystem

The FSA Layout Engine is nested under the FSA Vendor Engine as its internal layout subsystem, while retaining canonical policy authority. This is a logical and directory ownership boundary, not a transfer of authority to publication code.

## Canonical responsibilities

- Classify repositories as `fsa_managed`, `fsa_mirrored`, `fsa_imported`, or `fsa_template_consumer`.
- Record immutable platform identity separately from mutable owner/name.
- Resolve canonical source, mirror direction, delegated publisher, and upstream authority.
- Determine path-level ownership, template eligibility, exclusions, and vendor export eligibility.
- Emit deterministic, explainable decisions with policy/version references.

## Boundary rules

- Vendor Engine asks Layout for decisions; it cannot override them.
- Vendor identity/provenance never grants write authority.
- A vendor-consumer capability is orthogonal to a repository's primary relationship.
- Unknown or conflicting ownership is fail-closed.
- Layout changes require migration and parity tests against existing `config/fsa-layout.yml` and related registries before authority is moved or duplicated.

## Migration rule

Do not move or rename the existing canonical Layout Engine implementation until the current layout contract, consumers, schemas, validators, and workflows have been inventoried and parity tests exist. The nested directory begins as a documented subsystem boundary; code migration is a later, independently reviewable change.
