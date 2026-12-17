# NDGLSP — FSA project assembly profile

## Purpose

This profile applies FSA's project-assembly pattern to the New Democratic Green Liberal Socialist Party repository. It is deliberately separate from the Canada Government Engine's government-source monorepo manifest: NDGLSP is a civic/political organization project, not a government repository or an upstream-source import catalogue.

Destination: `Interested-Deving-1896/New-Democratic-Green-Liberal-Socialist-Party_NDGLSP`

Source basis: the uploaded Gemini Discussion Markdown and its linked discussion. The source's four-layer stack and seven organizing levels are preserved as proposals, not treated as adopted rules or verified legal structures.

## FSA responsibilities

- Validate the project profile and required safeguards.
- Produce deterministic, read-only work plans.
- Keep workstreams, dependencies, evidence, and review status explicit.
- Support repository documentation, schemas, tests, and CI.
- Preserve traceability from source proposal to reviewed project decision.

## NDGLSP workstreams

1. Source provenance and decision register.
2. Constitution, bylaws, membership boundaries, and internal accountability.
3. Jurisdiction mapping for federal, provincial/territorial, regional, county, municipal, district, and township organizing.
4. Four-layer policy platform and jurisdictional assignment.
5. Legal and factual validation against current official sources.
6. British Columbia local-pilot feasibility.
7. Privacy and data governance.
8. Non-election community finance architecture.
9. Digital infrastructure, accessibility, and communications.
10. Launch readiness, subject to human approval.

## Hard boundaries

FSA automation in this profile is documentation and validation assistance only. It must not:

- collect, store, import, or synchronize member, elector, volunteer, or donor personal data;
- accept contributions, move funds, or process campaign expenses;
- register a party or elector organization;
- endorse candidates, contact electors, or conduct campaign activity;
- publish draft material as adopted party policy;
- automatically merge constitutional, legal, financial, membership, candidate, or public-launch decisions.

The planner emits no write operations and always marks execution blocked. A passing CI run is a technical check, not legal approval, policy adoption, or authority to act.

## Relationship to the Canada Government Engine pattern

The CGE implementation introduced a manifest/schema/validator/read-only planner/CI approach. NDGLSP reuses that engineering pattern but uses a separate domain schema. CGE's jurisdiction-specific government-source requirements and Ageless Government Engine dependency are not imposed on NDGLSP.

## Readiness sequence

- Validate repository structure and draft status.
- Complete official-source legal research and record evidence with checked dates.
- Review governance, privacy, finance, accessibility, and policy drafts.
- Obtain explicit founding-group/member decisions.
- Only then consider any operational workflow, with a separate threat model, authorization, and human approval.
