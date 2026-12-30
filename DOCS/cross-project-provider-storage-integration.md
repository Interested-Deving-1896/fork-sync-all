# Cross-Project Provider, Community Finance and Decentralized Storage Integration

**Coordination:** [FSA issue #1849](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1849)  
**Status:** architecture proposal; implementation and provider qualification pending  
**Default posture:** offline-first, read-only, deny-by-default for external mutations

## 1. Purpose

This document defines a reusable integration boundary for business formation references, affiliate-program data, community finance, digital-asset exchange connectivity, and content-addressed/distributed storage across FSA, BDFS, UAAPI, Agnostic-Unified-AI-Agent-Framework, Made-To-Last-Infrastructure, Canada-Government-Engine, and NDGLSP.

The projects should consume common contracts rather than independently reimplement provider clients or copy provider code. Canonical source repositories and provider terms remain authoritative.

## 2. Project ownership

| Project | Owns | Must not become |
|---|---|---|
| FSA | Orchestration, provider registry, authorization, lifecycle, CI/workflow bindings and evidence | A custodian, exchange, fiscal host, incorporation agent or storage provider |
| UAAPI | Versioned provider-neutral schemas, normalized errors, capability and permission models | A store of provider credentials or a financial execution authority |
| BDFS | Canonical artifact production/admission, local data lifecycle, filesystem and storage backend integrations | An implicit paid Filecoin client or unrestricted remote publisher |
| Agnostic AI Agent Framework | Typed tool discovery, policy-aware planning, provenance display and human confirmation | An autonomous legal, financial or political operator |
| Made-To-Last Infrastructure | Long-term infrastructure composition, sustainability, continuity and component inventory | A second canonical implementation of BDFS/FSA/UAAPI |
| Canada Government Engine | Canadian jurisdiction and official-government-source mapping | A legal-advice service or government filing agent |
| NDGLSP | Internal governance design, lawful finance separation, public records and member-controlled decisions | A political persuasion, voter profiling or regulated contribution-processing system |

## 3. Provider families

### 3.1 OWNr — business formation and corporate administration reference

Source: https://www.ownr.co/company/about  
Partner information: https://www.ownr.co/partners  
OpenAffiliate record: https://github.com/Interested-Deving-1896/open-affiliate/blob/main/programs/ownr.yaml

Represent OWNr as a commercial service/provider reference for business registration, incorporation, minute books, corporate records, shareholder/management tooling and compliance support. Preserve jurisdiction coverage and exclusions as dated evidence. Current official provider pages and government registries take precedence over cached affiliate descriptions.

The supplied OpenAffiliate YAML record is marked `verified: false`. Its commission, cookie, payout, approval, network and other commercial fields are unverified observations, not validated terms. Keep the record unverified until checked against the current partner portal or written provider confirmation. Affiliate disclosures must be explicit wherever a referral relationship exists.

No automated account creation, incorporation, filing, legal advice, payment or representation is included.

### 3.2 OpenAffiliate / Affitor — affiliate data registry

Sources: https://github.com/Affitor and https://github.com/Interested-Deving-1896/open-affiliate

Treat OpenAffiliate as a public data source, not as proof that a program is active or that its terms are accurate. Preserve:
- source repository, file path, commit/revision and content digest;
- observed and last-verified timestamps;
- verification status and verifier;
- program owner, network, jurisdiction and eligibility;
- commission basis, currency, duration, cookie/attribution rules and payout thresholds;
- approval process, restrictions, marketing rules and required disclosure;
- explicit unknown/null values rather than guessed values.

Never convert unverified rates into revenue forecasts or recommendations.

### 3.3 Open Collective — platform, collective and fiscal-host distinctions

Sources: https://opencollective.com/ and https://github.com/opencollective

Model separately:
1. the Open Collective software/platform;
2. a Collective/project using the platform;
3. the Fiscal Host or independent legal entity that holds funds and accepts financial/legal responsibility;
4. the project’s internal governance and expense-approval authority.

A platform profile does not establish fiscal-host acceptance, legal status, tax treatment, or permission to solicit contributions in a jurisdiction. Any real fundraising, donations, expense approvals, reimbursements, payments or host application requires separate human authorization and legal/financial review.

For NDGLSP, treat political-party/elector-organization finance as a separate regulated domain. Do not route political contributions or membership dues through a generic open-source fiscal-host workflow without jurisdiction-specific legal confirmation and explicit approvals.

### 3.4 Bitbuy and CCXT — digital-asset exchange integration

Sources:
- https://bitbuy.ca/en-ca
- https://bitbuy.ca/en-ca/updates/balancing-your-crypto-portfolio-with-passiv
- https://github.com/Interested-Deving-1896/ccxt
- https://github.com/ccxt/ccxt/issues/11865
- https://github.com/ccxt/ccxt/issues/9159

The two upstream issues are historical: #11865 was closed as a duplicate of #9159; #9159 was closed in July 2025 with the maintainer's comment that an API interface/docs could not be found. The historical API documentation URL linked from #9159 (https://bitbuy.ca/en/bitbuy-api/) currently redirects to Bitbuy's main page rather than exposing API documentation. Bitbuy's current homepage identifies Bitbuy as part of Robinhood and as a trade name of CIRO-regulated Coinsquare Capital Markets Ltd; this corporate/product context does not establish an available public trading API. The 2021 Passiv article describes partner API-key connection and warns that the connected service may have permission to buy, sell or withdraw. Therefore current API availability, endpoint documentation, authentication, permissions and CCXT compatibility remain unverified.

Required audit before implementation:
- inspect the current fork and upstream exchange class inventory;
- locate current official Bitbuy API documentation and terms, verify endpoints/authentication/rate limits/market coverage and access eligibility;
- determine whether Bitbuy API access is currently granted by request or other account gating;
- compare documented capabilities to CCXT's unified API and current project conventions;
- produce mock fixtures and a capability matrix before any network client.

Initial capability policy:
- public market-data methods may be considered after documentation and endpoint verification;
- account read-only methods require separately scoped credentials and secure secret handling;
- order placement, cancellation, transfer, deposit, withdrawal and account mutations remain disabled by default and require separate explicit authorization, legal/compliance review and independent tests;
- no API keys in source, tests, logs, issue comments or agent context.

No investment advice, portfolio allocation recommendation, return forecast or trading strategy is provided by this integration.

### 3.5 IPFS — content addressing and retrieval

Primary concepts: https://docs.ipfs.tech/

Use content identifiers (CIDs), deterministic import settings, UnixFS/DAG semantics and CAR archives as appropriate. Separate:
- local blockstore and node operations;
- gateway/retrieval clients;
- pinning/replication policy;
- content verification and provenance;
- public publication and privacy classification.

A CID verifies content identity under the relevant codec/hash semantics; it does not prove source authenticity, legal ownership, confidentiality, availability, retention, or that a particular provider will keep content pinned. Private or sensitive data must not be placed on public networks without an explicit privacy/security assessment.

### 3.6 Filecoin and Lotus — persistent storage market and node implementation

Sources:
- https://spec.filecoin.io/
- https://github.com/filecoin-project/lotus
- https://docs.ipfs.tech/concepts/ipfs-implementations/

Treat Filecoin as a separate storage network and deal/incentive layer, not simply as another IPFS gateway. Lotus is a Filecoin implementation with node and storage-provider components. IPFS/Kubo serving and gateway behavior may require distinct components; current IPFS documentation identifies Boost and Curio in the storage-provider ecosystem, with Curio succeeding Boost and lotus-miner in relevant roles.

The adapter contract should separate:
- CAR preparation and import;
- provider discovery and qualification;
- deal proposal/acceptance and payment authorization;
- on-chain deal status and proof/availability observations;
- retrieval and integrity verification;
- renewal, repair, redundancy, retention and deletion/expiry policy;
- cost estimates, actual charges and evidence timestamps.

Do not create paid storage deals, send funds, expose wallet keys, operate a storage provider, or publish data as part of offline integration tests.

## 4. Proposed UAAPI contract families

Names below are proposals, not registered or accepted contracts:
- `business.provider-profile.v1`
- `affiliate.program-record.v1`
- `fiscal-host.capability-profile.v1`
- `exchange.capability-profile.v1`
- `exchange.market-observation.v1`
- `storage.content-object.v1`
- `storage.provider-profile.v1`
- `storage.deal-observation.v1`

Common metadata should include schema version, canonical provider identity, source URI, source revision/digest, observed_at, last_verified_at, jurisdiction/region, freshness policy, verification state, capabilities, permission scope, risk class, normalized errors and evidence references.

Provider capabilities must be enumerated rather than inferred from a generic connected/disconnected flag. Unknown capabilities are denied, not assumed.

## 5. BDFS storage architecture

BDFS should own canonical local artifact admission and content lifecycle. Proposed integration seams:
- IPFS/Kubo backend adapter for local import, CID calculation/verification, pin inspection and CAR export/import;
- Filecoin/Lotus metadata adapter for read-only node/deal observations;
- optional storage-provider orchestration interface behind an authorization boundary;
- integrity verifier that re-fetches or reads back content and compares the expected CID/digest;
- explicit retention, replication, privacy and cost policies.

Use the existing BDFS backend/engine/submodule conventions. Do not create a parallel artifact registry if an existing canonical manifest/store already owns identity and provenance.

## 6. FSA lifecycle and workflow policy

All new engines/capabilities begin as pending candidates. A validation workflow is not an operational provider binding. Do not claim Full Pipeline membership until the implementation, contract, authorization, workflow binding, exact-head CI and independent review requirements are accepted through the applicable FSA governance issues, including #1011, #1168 and #1175.

CI should use synthetic fixtures and fake providers. No workflow should receive production exchange, fiscal-host, affiliate, wallet, Lotus or storage-provider secrets merely to validate schemas.

## 7. Agent framework policy

Agents may:
- search and summarize public provider information with citations;
- compare documented capabilities and dated terms;
- prepare read-only plans and schema-valid requests;
- display unverified/stale data warnings;
- request user confirmation for any separately authorized external action.

Agents may not autonomously incorporate entities, file legal forms, solicit or route regulated contributions, approve expenses, pay affiliates, trade, withdraw assets, create storage deals, delete content, or publish private data.

## 8. Staged delivery

1. **Discovery:** inspect canonical repositories, current provider docs, licenses, API availability, jurisdiction and terms.
2. **Contracts:** add schemas and normalized capability/provenance models in UAAPI; offline fixtures only.
3. **Storage prototype:** BDFS local CID/CAR integrity workflow and read-only Filecoin/Lotus metadata model.
4. **FSA registration:** add pending manifest candidates and validation-only workflow bindings only after schemas and tests exist; preserve missing operational bindings explicitly.
5. **Agent integration:** expose scoped read-only discovery and planning tools with provenance and human confirmation.
6. **Project adoption:** MTLI, Canada Government Engine and NDGLSP consume the shared contracts for their respective domains.
7. **Provider qualification:** separate review and authorization for each live provider, permission scope and mutation type.

## 9. Acceptance evidence

- Exact source revisions and official provider documentation links.
- Versioned schemas, positive/negative fixtures and deterministic tests.
- OWNr program record remains `verified: false` until independently checked.
- CCXT Bitbuy disposition backed by actual fork/upstream source and current official API documentation.
- IPFS CID/CAR round-trip and tamper-detection tests.
- Filecoin/Lotus compatibility and component responsibility matrix.
- Explicit privacy, cost, jurisdiction, permission and risk assessments.
- Exact-head CI and independent review before any lifecycle promotion.
- No live financial, legal, credential, wallet, storage-deal, deletion, deployment or publication side effects.

## 10. Current status

This document is a cross-project architecture proposal only. It does not implement a provider adapter, establish commercial terms, qualify Bitbuy API access, create a fiscal-host relationship, authorize political fundraising, or enable IPFS/Filecoin/Lotus production writes.
