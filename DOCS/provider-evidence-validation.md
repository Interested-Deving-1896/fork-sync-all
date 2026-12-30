# Provider evidence contract and validation

Implementation: `scripts/provider-evidence.py`.

Machine-readable contract: `schema/provider-evidence.schema.json`.
The schema closes the top-level object, declares required fields, and constrains
provider/source enums, immutable object-ID shape, and timestamp format. The
Python validator remains authoritative for cross-field equality and canonical
provider-specific URL/path checks that JSON Schema alone does not establish.

This stage validates a provider evidence record for GitHub or GitLab. It
requires a canonical HTTPS project URL, an observed ref, a full immutable
commit ID, matching resolved/archive commit IDs, a provider-hosted archive URL
whose path identifies that exact repository and commit, an offset-aware
observation timestamp, and an explicit metadata source.

The validator is deliberately metadata-only. It performs no HTTP request,
redirect following, archive download, credential access, extraction, source
execution, or repository write. It rejects arbitrary hosts, URL credentials,
query strings, fragments, unsafe path components, mismatched commit IDs, and
secret-bearing fields. The validated output is evidence consistency, not proof
that the provider actually served the archive or that its bytes correspond to
the commit.

## Usage

```sh
python3 scripts/provider-evidence.py config/provider-evidence.github.example.json
python3 -m pytest -q tests/test_provider_evidence.py
```

## Evidence boundary

A successful result means only that the supplied metadata is internally
consistent with the supported provider URL shapes. It does not authenticate
the submitter, verify a provider response signature, establish archive
completeness, verify licensing, or compute a source snapshot digest. Those
remain separate gates. The next acquisition stage must use a fixed provider
API origin, allowlisted repository identity, exact commit pin, redirect
policy, bounded response size, and read-only permissions before it downloads
anything. The downloaded bytes must then pass the independent archive digest
normalizer already in this pipeline.

No arbitrary URL fetching is implemented by this validator.
