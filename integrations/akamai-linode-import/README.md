# Akamai / Linode import qualification (offline-only)

This directory defines an evidence-only import manifest and a local validator. It
does not clone, fetch, execute, register, publish, mirror, provision, or contact
GitHub, Akamai, Linode, or any other provider.

## Files

- `manifest.schema.json`: JSON Schema Draft 2020-12 contract.
- `manifest.example.json`: intentionally empty starter manifest; it is not an
  import allowlist.
- `validate_manifest.py`: stdlib-only validator. It prints the SHA-256 digest
  of the exact manifest bytes so a later decision can be bound to immutable input.
- `test_validate_manifest.py`: offline negative and positive tests.

## Required evidence per candidate

Record the exact source organization/repository, default branch, full 40-character
source commit SHA, visibility, archive/fork state, SPDX license identifier and
license evidence URL, provenance URL, source size, LFS/submodule presence,
branch/tag inclusion choices, destination owner/name, destination-collision
result, and explicit per-repository allowlist status.

The validator deliberately rejects archived or non-public repositories, unknown
or unlicensed candidates, unresolved destination collisions, and candidates not
explicitly allowlisted. Those are review blockers, not automatic exclusions from
future human consideration. A source SHA is an immutable inventory assertion;
this tool does not verify that the SHA exists upstream.

## Local validation

From this directory:

```sh
python3 -m unittest -v
python3 validate_manifest.py manifest.json
```

The empty example is expected to fail validation until independently gathered
evidence is added. No live network access is used by either command.

## Authorization boundary

A passing manifest means only that the supplied evidence fields are internally
consistent. It does not establish source ownership, license compatibility,
security, provenance, destination availability, or import permission.

Any later publication stage must be separately implemented and separately
authorized against the exact manifest SHA-256, destination owner/repository,
source revision set, and specific operation. A generic boolean such as
`CONFIRM_IMPORT=true` is insufficient. No authorization or publication command
is implemented here. Do not invoke the existing Clone Org, Merge Monorepo,
Import Repo, Repo Manifest, mirror, sync, or dispatch workflows as part of this
offline qualification.
