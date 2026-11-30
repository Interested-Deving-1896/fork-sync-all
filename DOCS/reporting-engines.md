# FSA Reporting Engines — initial contract

## Scope

The shared Reporting capability renders captured, normalized evidence into a versioned JSON envelope or a human-readable Markdown summary. The initial implementation is offline and read-only. It does not collect provider data, dispatch workflows, write to repositories, merge changes, publish releases, or deploy artifacts.

Run:

    python3 scripts/reporting.py input.json --format json
    python3 scripts/reporting.py input.json --format markdown --output report.md
    python3 -m unittest tests.test_reporting -v

The input is captured evidence, not a command to contact a provider. Every evidence item has a stable local ID, kind, state, and source reference. Evidence is sorted by ID and JSON object keys are sorted, making output stable for identical inputs including the caller-supplied generation timestamp.

## Report types

- general: general operational, audit, validation, CI, build, integration, coverage, or reconciliation evidence.
- committed: requires a full Git object ID, an explicitly named ref, and at least one evidence item marked verified. This validates the supplied evidence contract; it does not itself query Git or independently prove reachability.
- merged: requires a change identifier, target ref, merge method, optional merge SHA, and at least one verified evidence item. This validates the supplied evidence contract; it does not itself query GitHub/GitLab or independently prove a merge.

Observed is not verified. Empty, stale, inaccessible, conflicting, unsupported, or otherwise non-verified evidence yields inconclusive. A successful workflow invocation alone is not proof of a commit or merge. A merged report does not imply release, deployment, mirror propagation, or activation.

## Shared envelope

schema/report-envelope.schema.json defines the version 1.0 output envelope. It records report identity/type, generation time, producer/version, repository/revision/operation/run scope, sorted evidence references, claims, result state, and limitations. Commit and merge metadata are separate typed sections, required only for their respective report types.

The schema is a contract artifact. The initial Python implementation validates the safety-critical fields it consumes; it does not claim full JSON Schema validation because the core runtime uses only the Python standard library.

## Boundaries and next integration steps

- Reuse #1233 provenance and integrity evidence; do not replace its domain-specific analysis.
- #1237 owns operation identity, proof semantics, distinctions, and provider adapter contracts.
- #1129 owns monitoring collection, freshness/completeness, and its operational read model. Dashboards consume that read model.
- #1168 remains the single engine/capability manifest; #1175 owns actual workflow bindings.
- #1136 retains dispatch/catalogue responsibility; #1011 retains authorization.
- No event store, event bus, second dashboard, registry, scheduler, dispatcher, or mutation path is introduced.

The committed and merged producers are typed reporting paths in this shared envelope, not yet independent provider collectors. Real Git/ref and provider-backed verification, workflow bindings, registry registration, observability integration, and publication require follow-up implementation and evidence. Keep all three lifecycle states pending until those postconditions exist.
