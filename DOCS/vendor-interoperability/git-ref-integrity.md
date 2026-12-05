# Registered-import and mirror ref-map integrity evidence

`scripts/git-ref-integrity.py` compares two captured Git ref maps using the
shared UAAPI canonical JSON and typed SHA-256 contract. It is intended for
read-only evidence about registered imports and mirror-chain observations.

Input is validated against `schema/git-ref-map-observation.schema.json`.
Each side contains a provider label, credential-free repository identity, and
a non-empty list of fully-qualified `refs/heads/*` and `refs/tags/*` entries.
Each ref preserves its exact Git object ID and object type; annotated tag
peeled object IDs are retained when present. Ref names are unique and sorted
before canonicalization.

The tool emits typed SHA-256 digest records for the canonical and observed
ref-map manifests and reports missing, extra, object-ID, and object-type
differences. The comparison is deterministic and offline.

## Critical interpretation boundary

This hashes a canonicalized ref-name/object-ID manifest. It does **not** hash
Git objects or repository file contents, prove that a provider supplied a
complete or fresh ref listing, establish source authority, or prove
authenticity/provenance. Git object IDs remain Git identifiers and are not
relabeled as SHA-256 content digests. A matching ref-map digest is only parity
evidence for the captured ref metadata.

The tool does not read credentials, contact providers, push refs, update
`registered-imports.json`, trigger a sync, or mutate a mirror. It does not
replace the existing import/mirror workflows. A future workflow integration
must capture source and target refs read-only, record pagination/completeness
and observation time, recompute at trust boundaries, and require separate
authorization before any write.

Run offline:

```sh
python3 scripts/git-ref-integrity.py captured-ref-maps.json
python3 -m pytest -q tests/test_git_ref_integrity.py
```
