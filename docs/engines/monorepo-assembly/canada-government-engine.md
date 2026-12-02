# Canada Government Engine: public monorepo assembly plan

## Status

Proposal and implementation specification. This document does not claim that the destination repository has been created or that any upstream source has been imported.

- Destination: `Interested-Deving-1896/Canada-Government-Engine`
- Visibility: **public from creation** (explicit project-owner requirement)
- Assembly controller: Fork-Sync-All (FSA), through a dedicated Monorepo Assembly Engine
- Shared engine: Ageless Government Engine (AGE)
- Initial execution mode: inventory -> audit -> dry-run -> pilot -> verified batch imports

## Goals

Create a coherent, openly developed Canadian government technology and civic-infrastructure monorepo while preserving upstream provenance, licensing, maintainability, and the ability to synchronize selected upstreams.

The result is an independent technical/community project. It must not imply that it is an official Government of Canada, provincial, territorial, municipal, or agency service, or that any government endorses it.

## Public-by-default policy

The destination repository, branches, issues, pull requests, manifests, architecture decisions, CI configuration, tests, source inventories, provenance records, and audit summaries are public.

Original project code should use an OSI-approved license selected and documented before publication. Imported upstream code retains its original license, copyright notices, attribution, and applicable obligations. Never relicense upstream code without authorization. A source with incompatible, missing, unclear, or restrictive terms is quarantined from import pending a documented resolution; the public inventory records the reason without reproducing restricted material.

Public visibility is not permission to publish sensitive information. Exclude credentials, tokens, private keys, personal information, confidential or restricted government material, protected operational details, and datasets whose terms/privacy/sensitivity have not been reviewed. Publish redacted audit outcomes and remediation status, not secrets or exploit instructions.

## Proposed repository layout

```text
Canada-Government-Engine/
  README.md
  LICENSE
  GOVERNANCE.md
  SECURITY.md
  CONTRIBUTING.md
  CODE_OF_CONDUCT.md
  NOTICE
  sources/
    registry.yml
    inventories/
  federal/
  provinces-territories/
    alberta/
    british-columbia/
    manitoba/
    new-brunswick/
    newfoundland-and-labrador/
    northwest-territories/
    nova-scotia/
    nunavut/
    ontario/
    prince-edward-island/
    quebec/
    saskatchewan/
    yukon/
  shared-engines/
    ageless-government-engine/
  schemas/
  integrations/
  docs/
  tests/
  .github/
```

The 13 jurisdiction engines are separate modules with common contracts and independent provenance. Federal, provincial/territorial, civic-technology, and shared AGE components remain clearly distinguished.

## FSA Monorepo Assembly Engine requirements

This must be a dedicated engine, not a repurposing of FSA's fork/mirror-chain workflow.

1. **Provider-neutral source model:** provider adapter, canonical URL, owner/repository, default branch, visibility, archive status, license evidence, source category, jurisdiction, inclusion rationale, sync mode, and audit status.
2. **Inventory:** enumerate candidate repositories from supplied organizations; classify repository-by-repository. Do not import every repository in an organization by default.
3. **License and provenance:** retain upstream history where feasible; preserve notices; record source commit, import timestamp, source URL, license evidence, and transformation history.
4. **Assembly strategies:** prefer history-preserving subtree or equivalent imports. Submodules may be offered as an optional integration, not the sole monorepo composition mechanism.
5. **Deterministic synchronization:** idempotent incremental updates, conflict detection, explicit ownership boundaries, stable path mapping, and reproducible dry-runs.
6. **Safety:** no source writes; no forced updates; no destructive overwrite; explicit allowlists; secret/PII scanning; license checks; rollback plan.
7. **Independent verification:** read back destination trees and compare expected paths, source commit IDs, notices, and checksums. Tests must include negative cases for conflicting paths, missing licenses, private sources, archived repositories, and sensitive-data findings.
8. **Observability:** machine-readable run manifests and summaries, actionable failure classifications, and audit logs that do not leak secrets.
9. **CI:** schema validation, unit/integration tests, shell linting for shell components, and a dry-run on pull requests.
10. **Human review:** import batches require review before publication; automation must not silently make legal or sensitivity decisions.

## Initial jurisdiction map

| Jurisdiction | Module |
|---|---|
| Alberta | `provinces-territories/alberta` |
| British Columbia | `provinces-territories/british-columbia` |
| Manitoba | `provinces-territories/manitoba` |
| New Brunswick | `provinces-territories/new-brunswick` |
| Newfoundland and Labrador | `provinces-territories/newfoundland-and-labrador` |
| Northwest Territories | `provinces-territories/northwest-territories` |
| Nova Scotia | `provinces-territories/nova-scotia` |
| Nunavut | `provinces-territories/nunavut` |
| Ontario | `provinces-territories/ontario` |
| Prince Edward Island | `provinces-territories/prince-edward-island` |
| Quebec | `provinces-territories/quebec` |
| Saskatchewan | `provinces-territories/saskatchewan` |
| Yukon | `provinces-territories/yukon` |

## Shared Ageless Government Engine

AGE is a shared engine consumed by the federal and jurisdiction modules, not a competing jurisdiction module. Its initial reference set is:

- `Interested-Deving-1896/agelesslinux.org`
- `Interested-Deving-1896/agelesslinux.github.io`
- `Interested-Deving-1896/agelesslinux`
- `Interested-Deving-1896/store.agelesslinux.org`

AGE should translate the AgelessLinux concepts into reusable government/civic software practices: long-term maintainability, accessibility, portability, interoperability, migration, documentation, stable interfaces, and sustainable operation. These references must be reviewed for actual relevance and license compatibility before import; do not assume every file belongs in AGE.

## Supplied sources and inventory rules

The user supplied individual repositories and organizations including `government`, `canada-ca`, `bcgov`, `ongov`, `Quebecca`, `quebec`, `nsgov`, `GovAlta`, `codeforcanada`, `veteransaffairscanada`, `ServiceCanada`, `justicecanada`, `CybercentreCanada`, `OpenDemocracyManitoba`, `nl-gov`, `PEI-Education`, `GNWT`, `ytgov`, `ytgov-env`, and `cngo`, plus individually named repositories recorded in the source registry.

Organization URLs are inventory roots, not blanket import instructions. Enumerate public repositories, then decide relevance, jurisdiction, maintenance state, license, data sensitivity, and destination path for each candidate. Record excluded candidates and reasons. New Brunswick source discovery remains an explicit inventory task. The `canadaHCD` source requires content classification before a destination path is assigned; do not guess or silently discard it.

## Rollout gates

- Gate 0: confirm destination repository can be created as public and initialize governance/security files.
- Gate 1: complete candidate inventories and source metadata.
- Gate 2: complete license, provenance, privacy, and security review.
- Gate 3: validate manifest and produce a zero-write dry-run report.
- Gate 4: import one low-risk pilot source and independently verify history, paths, notices, and reproducibility.
- Gate 5: import reviewed batches, with rollback points and public run reports.
- Gate 6: enable scheduled synchronization only after deterministic conflict handling and negative tests pass.

No import is considered complete until independent readback confirms it.
