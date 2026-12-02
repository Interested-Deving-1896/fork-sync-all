# Canada Government Engine source inventory snapshot

- Snapshot date: 2026-12-02
- Scope: public GitHub repository metadata and first-page organization search results
- Purpose: discovery and triage only; not legal, privacy, security, or data-licensing approval
- Destination: `Interested-Deving-1896/Canada-Government-Engine` (not yet created)

## Individually supplied repositories

The following metadata was read from GitHub repository records. A blank SPDX license means GitHub did not report a recognized repository license; it does not establish permission to reuse the code or data.

| Repository | Default branch | GitHub license metadata / inspected license | Initial disposition |
|---|---|---|---|
| `Interested-Deving-1896/government.github.com` | `gh-pages` | None reported | License review required; government/open-source reference |
| `Interested-Deving-1896/gov` | `main` | None reported | License review required; Canadian government-services guide |
| `Interested-Deving-1896/open-sourcing-government` | `gh-pages` | None reported | License review required; open-government presentation |
| `Interested-Deving-1896/consuldemocracy` | `master` | AGPL-3.0 | Candidate; preserve AGPL obligations and review dependencies |
| `Interested-Deving-1896/cia` | `master` | Apache-2.0 | Content classification required; described as Swedish political-intelligence software, not Canadian government code |
| `Interested-Deving-1896/Riksdag-Regering-MCP` | `main` | None reported | License review required; Swedish government data integration reference |
| `Interested-Deving-1896/Sask-Open-Data-Sources` | `main` | None reported | License review required; verify data/source terms and dataset scope |
| `Interested-Deving-1896/canada-newfoundland-and-labrador-law` | `main` | NOASSERTION / Other | License review required; do not infer reuse rights from legal-source availability |
| `Interested-Deving-1896/pei-gis-grabber` | `master` | None reported | License review required; review upstream GIS dataset terms separately |
| `Interested-Deving-1896/canadaHCD` | `main` | GPL-3.0 | Described as an R interface to Canadian Historical Climate Data; content/data classification and data terms still require review |
| `Interested-Deving-1896/agelesslinux.org` | `main` | None reported | AGE reference candidate; license review required |
| `Interested-Deving-1896/agelesslinux.github.io` | `main` | None reported | AGE reference candidate; license review required |
| `Interested-Deving-1896/agelesslinux` | `main` | None reported | AGE reference candidate; license review required |
| `Interested-Deving-1896/store.agelesslinux.org` | `master` | None reported | AGE reference candidate; license review required |
| `cannabis-freedom-commons/cannabis-freedom-index` | `main` | MIT code; README states CC BY 4.0 for specified data; third-party data retains its own terms | Candidate for Canadian/international cannabis-law policy research; review data provenance, source terms, methodology, currency, and jurisdiction coverage |
| `cannabis-freedom-commons/cet` | `main` | MIT code; README/LICENSE state CC BY 4.0 for report text/data; images retain individual licenses | Security/privacy and data-sensitivity review required before copying reports; inspect personal information, source evidence, accuracy, location precision, and image rights |

All 16 repositories were reported public and not archived in the metadata snapshot. This is not a content-level security or privacy finding. No source has been marked approved for import by this report.

### Cannabis Freedom Commons scope notes

- Organization: https://github.com/cannabis-freedom-commons
- The organization currently surfaced two public repositories in the connected GitHub search: `cannabis-freedom-index` and `cet`. This is a search result, not a permanent or exhaustive inventory.
- Cannabis Freedom Index describes itself as a comparative index of personal cannabis laws, penalties, history, culture, and related research for countries and subnational jurisdictions. Its README states MIT for code and CC BY 4.0 for specified first-party data; data from other parties retains its own terms.
- Cannabis Enforcement Tracker describes a global, sourced record of cannabis enforcement events and exposes structured reports and country-level JSON data. Its README/LICENSE state MIT for code and CC BY 4.0 for report text/data, while images retain their own licenses.
- Potential CGE value: comparative policy research, Canadian federal/provincial law context, legal-history references, civic research, and documentation of enforcement impacts. Treat it as independent research, not an official Canadian government source or authoritative legal advice.
- Do not bulk-copy datasets or reports yet. The enforcement tracker may contain personal information or sensitive case details; verify lawful basis, data minimization, accuracy, source terms, image licenses, and harm risks before republishing. Preserve attribution and dataset-level terms.
- No source commit SHA has been pinned, and neither repository is approved for import.

All 16 repositories were reported public and not archived in the metadata snapshot. This is not a content-level security or privacy finding. No source has been marked approved for import by this report.

## Organization discovery

The organization searches returned the following visible result counts. These are search-result counts, not verified complete organization inventories; several results reached the 100-result query cap. Repository names, descriptions, default branches, archive status, and license metadata still need a dedicated paginated inventory export and relevance review.

| Owner | Results returned | Discovery note |
|---|---:|---|
| `government` | 1 | Search returned `welcome`; organization root is an inventory source only |
| `canada-ca` | 70 | Mix of active and archived federal digital-government repositories |
| `bcgov` | 100 | Reached 100-result cap; paginate before treating inventory as complete |
| `ongov` | 32 | Includes digital standards, design systems, open data, and service tooling |
| `Quebecca` | 13 | Quebec civic/digital projects; relevance and organizational relationship require review |
| `quebec` | 2 | Search returned `req` (archived) and `data` |
| `nsgov` | 8 | Small visible result set; individual content review required |
| `GovAlta` | 54 | Mix of government service, design-system, training, and prototype repositories |
| `codeforcanada` | 2 | Search returned `parking-snitch` and `hexbin`; validate owner identity and relevance |
| `veteransaffairscanada` | 3 | Benefits directory, public site, and Drupal tooling |
| `ServiceCanada` | 32 | Includes service delivery, analytics, design-system, and content tooling |
| `justicecanada` | 14 | Includes legal XML, DTD, architecture, and departmental tooling |
| `CybercentreCanada` | 100 | Reached 100-result cap; includes Assemblyline ecosystem; paginate and review security-sensitive operational context |
| `OpenDemocracyManitoba` | 24 | Civic election, council-document, parser, and geospatial projects |
| `nl-gov` | Search rejected | Search API returned validation error; organization/repository discovery remains unresolved |
| `PEI-Education` | 8 | Education-related repositories; confirm jurisdiction fit and data sensitivity |
| `GNWT` | 1 | Search returned `consistent-user-experience`; further discovery needed |
| `ytgov` | 61 | Mix of Yukon digital services, geospatial, CKAN, and other projects |
| `ytgov-env` | 3 | Environmental/GIS-related repositories; inspect dataset terms |
| `cngo` | 1 | Search returned `geochem-dataset`; likely requires dataset provenance and licensing review |
| `cannabis-freedom-commons` | 2 | Search surfaced `cannabis-freedom-index` and `cet`; individual review required, not a blanket import |

## Important interpretation rules

- Search-result counts are not complete inventories. Owners with 100 results must be paginated; search results can omit repositories.
- The `nl-gov` search request failed validation. Do not interpret that as proof the organization or its repositories do not exist.
- No New Brunswick government/civic source has yet been verified. Keep New Brunswick discovery open.
- Organization membership or public visibility does not imply endorsement, relevance, or permission to import.
- Government/cybersecurity repositories may include operational configurations, threat intelligence, vulnerability details, or other sensitive material. Public visibility alone is not enough to approve them for aggregation.
- Code licenses do not automatically license associated datasets, documentation, trademarks, or third-party assets.
- A repository-level SPDX identifier is only initial evidence. Inspect the actual LICENSE/NOTICE files, dependencies, data files, and provenance before import.
- Cannabis policy and enforcement data are not official government records merely because they describe laws or enforcement events. Preserve the publisher's methodology and attribution; independently verify Canadian legal claims and any personal or sensitive details before reuse.

## Next audit sequence

1. Paginate each organization inventory and save a machine-readable repository metadata snapshot.
2. Select only projects that directly support the federal, provincial/territorial, civic, accessibility, open-data, or shared AGE goals.
3. Inspect README, LICENSE, NOTICE, dependency manifests, data directories, and recent activity for each selected project.
4. Record source commit SHA, canonical URL, default branch, license evidence, archive status, content category, data sensitivity decision, and destination path.
5. Keep every source in candidate or review-required state until an authorized reviewer approves it.
6. Run the future FSA manifest validator and zero-write dry-run before any destination mutation.
7. For Cannabis Freedom Commons, review the CFI's country/province datasets and external data-source terms separately from its code; review CET report content and media item-by-item before any data import.
