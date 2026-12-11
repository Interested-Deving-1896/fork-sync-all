# FSA Reporting Engines — initial contract

## Scope

The shared Reporting capability renders captured, normalized evidence into a versioned JSON envelope or a human-readable Markdown summary. The initial implementation is offline and read-only. It does not collect forge-provider data, dispatch workflows, write to repositories, merge changes, publish releases, or deploy artifacts.

Run:

    python3 scripts/reporting.py input.json --format json
    python3 scripts/reporting.py input.json --format markdown --output report.md
    python3 scripts/reporting_git.py --repo /path/to/clone --commit <full-sha> --ref refs/heads/main
    python3 -m unittest tests.test_reporting tests.test_reporting_git -v

The general renderer consumes captured evidence; it never contacts a provider. Every evidence item has a stable local ID, kind, state, and source reference. Evidence is sorted by ID and JSON object keys are sorted, making output stable for identical inputs including the caller-supplied generation timestamp.

## Report types

- general: general operational, audit, validation, CI, build, integration, coverage, or reconciliation evidence.
- committed: requires a full Git object ID, an explicitly named ref, and verified evidence. The generic renderer validates the supplied evidence contract; it does not itself query Git.
- merged: requires a change identifier, target ref, merge method, optional merge SHA, and verified evidence. The generic renderer validates the supplied evidence contract; it does not itself query GitHub/GitLab or independently prove a merge.

Observed is not verified. Empty, stale, inaccessible, conflicting, unsupported, or otherwise non-verified evidence yields inconclusive. A successful workflow invocation alone is not proof of a commit or merge. A merged report does not imply release, deployment, mirror propagation, or activation.

## Local Git committed-evidence adapter

`scripts/reporting_git.py` is the first concrete committed-evidence producer. It uses read-only local Git commands to:

- require a full commit object ID and resolve it as a commit;
- resolve the requested ref and test commit ancestry with `git merge-base --is-ancestor`;
- report `verified` only when the commit is reachable from that resolved ref;
- report an existing but unreachable commit as `inconclusive`;
- capture parents, author/committer names and timestamps (without email addresses), changed paths, and a short change summary;
- use a first-parent diff for merge commits so their change view is explicit and does not double-count all parents.

The adapter does not fetch, push, update refs, or contact GitHub/GitLab. Its proof is scoped to the local clone and the resolved local ref at observation time; it does not prove the remote provider currently advertises that ref. Author/committer names and timestamps are commit metadata, not authenticated identity assertions; email addresses are omitted. The emitted evidence item can be incorporated into a committed report, with the adapter's limitations preserved.

## Shared envelope

`schema/report-envelope.schema.json` defines the version 1.0 output envelope. It records report identity/type, generation time, producer/version, repository/revision/operation/run scope, sorted evidence references, claims, result state, and limitations. Commit and merge metadata are separate typed sections, required only for their respective report types.

The schema is a contract artifact. The initial Python renderer validates the safety-critical fields it consumes; it does not claim full JSON Schema validation because the core runtime uses only the Python standard library.

## Boundaries and next integration steps

- Reuse #1233 provenance and integrity evidence; do not replace its domain-specific analysis.
- #1237 owns operation identity, proof semantics, distinctions, and provider adapter contracts.
- #1129 owns monitoring collection, freshness/completeness, and its operational read model. Dashboards consume that read model.
- #1168 remains the single engine/capability manifest; #1175 owns actual workflow bindings.
- #1136 retains dispatch/catalogue responsibility; #1011 retains authorization.
- No event store, event bus, second dashboard, registry, scheduler, dispatcher, or mutation path is introduced.

The local Git adapter advances committed reporting, but the merged producer still lacks a provider-backed read-only adapter that validates PR/MR state and post-merge target-ref evidence. Workflow bindings, registry registration, observability integration, and publication also require follow-up implementation and evidence. Keep all three lifecycle states pending until their actual postconditions exist.
