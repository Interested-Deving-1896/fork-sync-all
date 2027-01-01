# FSA Origins source manifest

## Purpose and ownership

FSA owns the versioned, read-only source identity contract. The manifest is an
inventory/provenance input for consumer integrations; it is not a sync queue,
authorization grant, mirror instruction, or template-propagation instruction.

The current BDFS inventory was derived from the exact BDFS repository tree at
`7e38f8ab69b4bf7f010f5d03a8be1f260a7b3fd2`, its `.gitmodules` blob
`dfadd8f61b08afccb64aaeaf12474e616fb90f7c`, and the tree's 15 gitlink entries.
Each `pinned_revision` is the exact gitlink SHA at that inventory commit.

## Evidence boundaries

BDFS `README.md` currently says: "Original project — no upstream influences
recorded." This is retained as `readme_origins_status`; the submodule inventory
does not silently rewrite or reinterpret that statement. The manifest therefore
records only facts supported by `.gitmodules` and Git tree metadata:

- canonical URL from each submodule declaration;
- exact immutable gitlink revision;
- BDFS owning/consumer repository and submodule path;
- evidence commit, `.gitmodules` blob SHA, and gitlink SHA.

The following remain explicitly unknown and must not be inferred: Interested-Deving
working-fork URLs, OSP/OOC or GitLab mirror destinations, adapter implementation
paths, SPDX licenses, supported platforms, supported architectures, branch/tag
names. All 15 entries remain `needs_review`; none is operationally accepted.

## Contract

- Schema: `schemas/origins-source-manifest.schema.json` (JSON Schema 2020-12).
- Data: `config/origins-source-manifest.json`.
- Validator: `scripts/validate-origins-source-manifest.py`.
- Tests: `tests/test_validate_origins_source_manifest.py`.

The validator checks schema conformance, unique source IDs/paths, URL-host
consistency, immutable 40-character revisions, evidence-to-inventory consistency,
and safe relative adapter paths. A source cannot be marked `validated` or
`accepted` until adapter, license, platform, and architecture evidence is present.

## Consumer boundary

UAAPI remains the generic transport/client foundation. FSA-API control-plane
routes, credentials, token configuration, and unrelated workflows are not part
of this manifest and must not be propagated to BDFS. BDFS owns its integration
routes/adapters and registry implementation.

Any future API adapter must begin read-only (list, inspect, validate,
provenance, compatibility, status), enforce authentication and least privilege,
and must not invoke imports, publication, activation, workspace mutation, or host
operations.

## Propagation and operational safety

This change does not modify template-consumer membership, template profiles,
Origins synchronization, submodule pins, mirror configuration, or API routes.
Do not dispatch `sync-upstream-sources.yml`, template propagation/flush, mirror
workflows, or any provider mutation for this contract. A later delivery phase
requires a separate dry-run, exact path allowlist, ownership check, exact source
SHA, review, and explicit authorization under FSA #1011.
