# Canada Government Engine source inventory snapshot

- Snapshot date: 2026-12-03
- Scope: public GitHub repository metadata and partial paginated organization search results
- Purpose: discovery and triage only; not legal, privacy, security, or data-licensing approval
- Destination: `Interested-Deving-1896/Canada-Government-Engine` (not yet created)

## Federal policy references: sovereign AI compute and Canada Strong Fund

The following three official federal publications have been added to the manifest as policy references. They are source links and contextual records, not repositories or blanket authorization to reproduce underlying datasets, branding, or program materials.

- **Canadian Sovereign AI Compute Strategy** — Innovation, Science and Economic Development Canada: https://ised-isde.canada.ca/site/ised/en/canadian-sovereign-ai-compute-strategy. The strategy describes three coordinated pillars: mobilising private investment through the AI Compute Challenge, building public supercomputing infrastructure (including the AI Sovereign Compute Infrastructure Program), and expanding access through the AI Compute Access Fund. This is relevant to federal digital infrastructure, AI capacity, data/IP protection, domestic compute, and intergovernmental coordination. Program eligibility, funding availability, application status, and implementation details can change; link to the live official page rather than copying time-sensitive program text.
- **Canada Strong Fund announcement** — Department of Finance Canada, April 2026: https://www.canada.ca/en/department-finance/news/2026/04/canada-strong-fund.html. This announcement describes the proposed national sovereign wealth fund, initial federal capitalisation, commercial investment approach, arm's-length governance intent, and a future retail participation product. Preserve the publication date and distinguish announcement-stage statements from subsequent legal establishment, operational status, and current retail availability.
- **Canada Strong Fund: Technical Backgrounder** — Department of Finance Canada: https://www.canada.ca/en/department-finance/services/publications/canada-strong-fund-technical-backgrounder.html. This provides a more detailed description of mandate, co-investment and strategic-investment streams, instruments, capitalisation, governance, public reporting, and the proposed retail product. It should be treated as an explanatory policy document, not enacted legislation, formal offering documentation, or investment advice.
- Recommended CGE location: federal policy/reference catalogue (for example, `federal/policy/`), with publisher, publication/update date, canonical URL, document type, subject tags, and last-checked date recorded in metadata. Keep the original official pages as the authoritative sources and periodically re-check them.
- No government software, datasets, logos, or other assets have been imported as part of adding these references. The CGE remains independent and must not imply Government of Canada endorsement.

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
| `Interested-Deving-1896/caf-ranks` | `master` | Open Government Licence – Canada 2.0 (README, LICENSE.md, and package.json inspected) | Candidate bilingual CAF rank reference; package metadata points to upstream `benhovinga/caf-ranks`; compare fork/upstream contents and preserve OGL attribution; rank tables cite Canada.ca and Open Government Portal data |
| `dnd-mdn/canada-api` | `main` | MIT (LICENSE inspected; copyright attributed to His Majesty the King as represented by the Minister of National Defence) | Candidate API wrapper for public Canada.ca content; MIT covers software, not automatically the underlying retrieved Canada.ca content |
| `bcgov/bc-laws-api` | `master` | Apache-2.0 for `/code`; Queen's Printer Licence – British Columbia 1.0 for `/docs`; API content has separate terms | Public, active BC legislation API candidate; inspect and preserve code/document/content licence boundaries before any import |
| `cannabis-freedom-commons/cannabis-freedom-index` | `main` | MIT code; README states CC BY 4.0 for specified data; third-party data retains its own terms | Candidate for Canadian/international cannabis-law policy research; review data provenance, source terms, methodology, currency, and jurisdiction coverage |
| `cannabis-freedom-commons/cet` | `main` | MIT code; README/LICENSE state CC BY 4.0 for report text/data; images retain individual licenses | Security/privacy and data-sensitivity review required before copying reports; inspect personal information, source evidence, accuracy, location precision, and image rights |

The 16 repositories in the original inventory were reported public and not archived. The two additional repositories were confirmed public; the compact metadata response did not provide an explicit archive-state value for them. This is not a content-level security or privacy finding. No source has been marked approved for import by this report. This is not a content-level security or privacy finding. No source has been marked approved for import by this report.

### British Columbia legislation API review

- `bcgov/bc-laws-api` is public, not archived, and uses the `master` default branch in the current GitHub metadata response.
- Its README describes a production API providing machine-consumable XML access to British Columbia provincial legislation. It explicitly separates repository code, documentation, and API content licensing.
- The README identifies Apache License 2.0 for code under `/code` and Queen's Printer Licence – British Columbia 1.0 for documents under `/docs`. Separately, the current official BC Laws site publishes the King's Printer Licence – British Columbia, version 1.1, for licensed legislative information; this is distinct from the repository's older `/docs` licence file and from the code licence. The current licence requires accuracy/currentness diligence and preservation of notices and a specified attribution statement. The repository root has no single LICENSE file; preserve per-directory licences and apply the content licence appropriate to each collection before data reuse.
- Candidate destination: `provinces-territories/british-columbia/integrations/bc-laws-api`. Status remains candidate; no source commit is pinned and no code or legislation data has been imported.

### CAF ranks, DND/MDN, and Forces Assets scope notes

- `Interested-Deving-1896/caf-ranks` documents bilingual English/French rank names and abbreviations for the Canadian Army, Royal Canadian Air Force, and Royal Canadian Navy. Its README cites the official Canada.ca rank pages and Open Government Portal dataset `a503f0de-b081-4b8f-ae69-651f8c95d676`.
- The repository's README and `LICENSE.md` identify Open Government Licence – Canada 2.0; `package.json` repeats `OGL-Canada-2.0`. Attribute the Information Provider and link the licence. The licence excludes personal information, third-party rights not held by the provider, official symbols, and any suggestion of official endorsement. The package metadata points to `benhovinga/caf-ranks`; compare the user-owned copy with that upstream before pinning/importing.
- `dnd-mdn/canada-api` describes a Node/browser API wrapper for public Canada.ca content. Its LICENSE is MIT and attributes copyright to His Majesty the King as represented by the Minister of National Defence. The MIT software licence does not by itself relicense pages or assets fetched through the API; assess each content source separately.
- The `dnd-mdn` organization search surfaced 14 public repositories. `canforgen-formatter` was identified by name/README as a CANFORGEN formatter; keep it behind content, provenance, license, and sensitivity review. Do not assume the organization root is a blanket import instruction.
- The supplied `https://forces-assets.canada.ca/github/` page could not be retrieved by the review tooling on 2026-12-02. It is recorded as an unverified external reference only. Verify current ownership, scope, terms, asset rights, and sensitivity before using or reproducing any material.
- No CAF ranks, DND API, CANFORGEN content, or Forces Assets material has been imported; no source commit has been pinned and no new source has been approved for import.

### Cannabis Freedom Commons scope notes

- Organization: https://github.com/cannabis-freedom-commons
- The organization currently surfaced two public repositories in the connected GitHub search: `cannabis-freedom-index` and `cet`. This is a search result, not a permanent or exhaustive inventory.
- Cannabis Freedom Index describes itself as a comparative index of personal cannabis laws, penalties, history, culture, and related research for countries and subnational jurisdictions. Its README and LICENSE-DATA confirm MIT for code and CC BY 4.0 for specified first-party data; data from other parties retains its own terms.
- Cannabis Enforcement Tracker describes a global, sourced record of cannabis enforcement events and exposes structured reports and country-level JSON data. Its README/LICENSE state MIT for code and CC BY 4.0 for report text/data, while images retain their own licenses.
- Potential CGE value: comparative policy research, Canadian federal/provincial law context, legal-history references, civic research, and documentation of enforcement impacts. Treat it as independent research, not an official Canadian government source or authoritative legal advice.
- Do not bulk-copy datasets or reports yet. The enforcement tracker may contain personal information or sensitive case details; verify lawful basis, data minimization, accuracy, source terms, image licenses, and harm risks before republishing. Preserve attribution and dataset-level terms.
- No source commit SHA has been pinned, and neither repository is approved for import.

## New Brunswick source discovery

- Official Government of New Brunswick Direct Access page: https://www2.gnb.ca/content/gnb/en/departments/10/open-data/direct_access.html. The page describes live geospatial services and datasets and points users to an Open Government Licence.
- Official Open Government Licence – New Brunswick: https://www.gnb.ca/en/campaign/geonb/open-government-license.html. It permits reuse subject to attribution and excludes personal information, third-party rights the provider cannot license, official symbols, and records not accessible under New Brunswick access/privacy law. It also contains non-endorsement and no-warranty terms.
- The Government of Canada's Open Resource Exchange public-administration repository catalogue lists Alberta, British Columbia, Nova Scotia, and Ontario among provincial GitHub groups, but does not list New Brunswick in its displayed provincial section. This is a non-exhaustive catalogue, not proof that no GNB GitHub repositories exist.
- No official GNB GitHub organization or repository was verified in this pass. Record the Direct Access portal as a candidate data-source reference only; review dataset-level terms, attribution, personal-information exclusions, third-party rights, accuracy, and update cadence before any data use. Do not treat the portal as approval to bulk-download or republish its datasets.

## New Brunswick digital service design system discovery

- Official GNB page: https://www.gnb.ca/en/topic/your-gov/digital/digital-first/gnb-design-system.html identifies the GNB Design System as the government's official reusable components, standards, guidelines, and best practices for accessible public-facing websites and digital services.
- The published GNB directive 7115-004 says business units must use the design system for new public-facing websites, web pages, and digital services. The directive is published by the Office of the Chief Information Officer and was published/updated in May 2026.
- The GNB Digital Service Standard toolkit says users must request access to obtain the design-system documentation and code. The current public page therefore establishes an official design-system reference, not an openly licensed source repository. Do not scrape, reproduce, or redistribute its code/design assets without confirming access conditions and reuse rights.
- Public toolkit reference: https://www3.gnb.ca/digitalstandard/toolkit-design-system.html. It also documents accessibility expectations, including WCAG 2.2 AA, and service-design practices.
- No public GNB-owned GitHub source repository was verified in this pass. Record this as an official architectural/design-system reference with access-controlled implementation assets, not as an import candidate.

## Organization discovery

The organization searches returned the following visible result counts. These are search-result counts, not verified complete organization inventories; several results reached the 100-result query cap. Repository names, descriptions, default branches, archive status, and license metadata still need a complete paginated inventory export and relevance review. The latest BC Gov search retrieved at least 400 results across four pages; this remains a partial discovery snapshot, not an exhaustive count.

| Owner | Results returned | Discovery note |
|---|---:|---|
| `government` | 1 | Search returned `welcome`; organization root is an inventory source only |
| `canada-ca` | 70 | Mix of active and archived federal digital-government repositories |
| `bcgov` | 400+ | Four pages of 100 results each retrieved in the latest search pass; continue pagination and do not treat as complete |
| `ongov` | 32 | Includes digital standards, design systems, open data, and service tooling |
| `Quebecca` | 13 | Quebec civic/digital projects; relevance and organizational relationship require review |
| `quebec` | 2 | Search returned `req` (archived) and `data` |
| `nsgov` | 8 | Small visible result set; individual content review required |
| `GovAlta` | 54 | Mix of government service, design-system, training, and prototype repositories |
| `codeforcanada` | 2 | Search returned `parking-snitch` and `hexbin`; validate owner identity and relevance |
| `veteransaffairscanada` | 3 | Benefits directory, public site, and Drupal tooling |
| `ServiceCanada` | 32 | Includes service delivery, analytics, design-system, and content tooling |
| `justicecanada` | 14 | Includes legal XML, DTD, architecture, and departmental tooling |
| `OpenDemocracyManitoba` | 24 | Civic election, council-document, parser, and geospatial projects |
| `nl-gov` | Search rejected | Search API returned validation error; organization/repository discovery remains unresolved |
| `PEI-Education` | 8 | Education-related repositories; confirm jurisdiction fit and data sensitivity |
| `GNWT` | 1 | Search returned `consistent-user-experience`; further discovery needed |
| `ytgov` | 61 | Mix of Yukon digital services, geospatial, CKAN, and other projects |
| `ytgov-env` | 3 | Environmental/GIS-related repositories; inspect dataset terms |
| `cngo` | 1 | Search returned `geochem-dataset`; likely requires dataset provenance and licensing review |
| `CybercentreCanada` | 139 | Two connected GitHub search pages returned 100 + 39 repositories; inventory remains subject to pagination/API completeness. Official organization profile is verified against cyber.gc.ca. Security tooling and threat-related repositories require heightened screening; no blanket import |
| `dnd-mdn` | 14 | Search returned 14 public repositories; includes `canada-api` and `canforgen-formatter`; inspect individually and do not assume every repository is suitable |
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
7. For Cannabis Freedom Commons, review the CFI's country/province datasets and external data-source terms separately from its code; review CET report content and media item-by-item before any data import.\n8. For CAF ranks, compare the fork with its named upstream and verify source-data currency and attribution. For DND/MDN, assess each repository separately; review CANFORGEN content handling and the Forces Assets page before use.
