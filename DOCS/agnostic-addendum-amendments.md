# Agnostic Addendum & Amendments Engine

## Purpose

Provide a traceable, version-pinned lifecycle for supplemental additions and formal proposed changes to authoritative FSA records.

- **Addendum:** supplemental clarification or requirement appended to an identified source revision. The original content is preserved; the generated diff must contain additions, not silent replacement.
- **Amendment:** a proposed replacement/change to an identified source revision, with the original retained by its immutable source reference and a precise before/after diff.

## Responsibilities

- Capture stable change ID, source identity/revision, original, proposal and resulting-content digests, reason, author/provenance, affected sections, and intended outcome.
- Generate deterministic unified diffs.
- Detect overlapping proposals against the same source revision and affected sections, including prior records emitted by this module.
- Track proposed, in-review, approved, adopted, rejected, and superseded states.
- Preserve append-only transition history and evidence references.
- Represent reversal or rollback as a new revision; never rewrite prior history.
- Identify affected downstream engines/workflows/contracts through references supplied by canonical owners; do not create a parallel dependency graph or registry.

## Authority boundaries

This engine is a change-proposal lifecycle, not an authorization authority. Approval/adoption states do not grant permission to mutate a repository, provider, workflow, credential, setting, or production resource. Any such mutation requires a fresh #1011 decision at the actual writer boundary. #1168 remains the sole engine registry; #1175 owns workflow bindings; #1237/#1248 own operation identity and evidence/verification contracts; #962 owns top-level lifecycle.

## Initial implementation

`fsa/addendum_amendments.py` is an offline standard-library evaluator. It creates proposal dictionaries and returns a copied record for state transitions. For addenda, it appends supplemental text to the pinned source text; for amendments, it computes a replacement proposal. It does not persist records, approve changes, apply patches, or call provider APIs. Conflict detection is limited to supplied prior records; incomplete history is not treated as a complete conflict scan.

## Verification

Run:

```sh
python -m unittest discover -s tests -p 'test_addendum_amendments.py' -v
```

Tests cover addendum/amendment distinction, revision pinning, diffs, conflict detection, append-only history, transition validation, and explicit no-authorization/no-mutation results.
