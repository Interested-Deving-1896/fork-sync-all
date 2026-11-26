# Get Involved Engine

**Status:** Initial offline core implemented on a feature branch; provider discovery and onboarding integrations remain future phases. Tracked in [issue #1139](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1139).

## Purpose

The Get Involved Engine provides a provider-neutral path for people to discover
projects, understand how to participate, identify contribution opportunities,
prepare, contribute through project-approved channels, and follow their
progress. It supports contributors with different skills and experience; it
must not assume that contribution means writing code.

KDE's [Get Involved](https://community.kde.org/Get_Involved) page is an
external design reference for broad contribution pathways. FSA and the OpenOS
Project are independent; this engine does not represent KDE affiliation,
endorsement, shared governance, or permission to use KDE infrastructure.

## Architectural placement

Implement one Get Involved Engine with modular capabilities and provider
adapters. Do not create a second project registry, dependency graph, workflow
orchestration system, progress journal, checkpoint store, or authorization
gate.

| Existing authority | Get Involved integration |
|---|---|
| FSA Stack Linkage / Graph Engine (#1029) | Resolve project, repository, upstream, mirror, team, and dependency identities |
| Documentation Intelligence (#1128) | Read authoritative contribution docs; produce evidence-linked onboarding guidance |
| End-to-End Verification (#962) | Evaluate whether a defined onboarding or contribution workflow actually met its acceptance criteria |
| Progress and Checkpoint services (#1126) | Persist lifecycle events and immutable evidence references; derive progress views |
| Global Control Plane and Authorization Gate (#1011) | Authorize any future mutation at the actual writer boundary |
| Accessibility and localization systems | Provide accessible, translatable discovery and onboarding surfaces |
| Existing provider adapters | Retrieve repository, issue, project, and community metadata read-only |

The engine is a discovery and onboarding domain service. It does not become a
general-purpose orchestrator or a source of authorization.

## Contributor journey

1. **Discover** — list projects, communities, teams, and contribution routes
   from known, revision-pinned sources.
2. **Orient** — explain purpose, project maturity, governance, license, Code of
   Conduct, communication routes, contribution policy, and upstream/mirror
   boundaries.
3. **Match** — let a person filter by interest, skill, experience, contribution
   mode, language, accessibility requirements, and learning goals.
4. **Prepare** — show verified prerequisites, development setup, onboarding
   checklists, beginner guidance, and appropriate support routes.
5. **Participate** — link to project-approved issue, discussion, review,
   documentation, testing, design, translation, packaging, infrastructure,
   outreach, or other contribution paths.
6. **Track** — connect the contributor's chosen work to the existing lifecycle
   journal and checkpoint/evidence services.
7. **Grow** — suggest learning paths and next steps without assigning roles,
   implying maintainer approval, or granting permissions.

## Contribution taxonomy

Support, where the project has evidence for it:

- software development, code review, bug triage, and release validation;
- testing, reproducibility, QA, and usability;
- documentation, tutorials, examples, and technical writing;
- UX, artwork, design, and accessibility;
- translation and internationalization;
- packaging, kernels, distribution integration, and build systems;
- CI, automation, infrastructure, containers, and operations;
- user support, community work, moderation, outreach, events, and mentorship;
- research, architecture, and project proposals;
- financial or material support through verified project-approved channels.

A category is not proof that an opportunity is currently open.

## Provider-neutral records

The first schema version should define at least:

- **Project:** stable project identity, provider/namespace, repository or
  canonical URL, source/mirror role, description, status, owners, and evidence.
- **Community:** stable identity, governance, Code of Conduct, public
  communication routes, and project associations.
- **Contribution path:** contribution mode, skills, experience, language,
  accessibility considerations, prerequisites, and instructions.
- **Opportunity:** exact source identity and URL, issue/task identity where
  applicable, status, maintainer/team ownership, beginner suitability and
  effort only when explicitly evidenced.
- **Onboarding step:** prerequisite, action, completion condition, evidence
  requirement, dependencies, and responsible human/project.
- **Evidence reference:** provider, source URL, repository/ref/object ID,
  retrieval timestamp, source revision, provenance, freshness, completeness,
  and redaction state.

All records require schema version and stable correlation identifiers.
Distinguish verified, inferred, stale, unavailable, incomplete, and unverified
states. Never convert unknown into available.

## Matching and user control

Matching must be explainable, deterministic where practical, and user-directed.
Show why an opportunity matches the selected filters and cite the source for
each material claim. Do not create opaque contributor scores, infer sensitive
traits, expose private profiles, or rank people for maintainers. Skills,
interests, language, availability, and accessibility preferences are optional
and user-controlled.

## Mutation and safety boundary

Discovery, matching, and recommendations are read-only. No action may
automatically create an issue, comment, assign a task, invite a contributor,
change repository settings, grant access, send a message, publish content, or
propagate a mirror.

Any future opt-in interaction must:

- be disabled by default;
- display the exact provider, target, payload, and consequence;
- require explicit human confirmation;
- pass through the one canonical Global Authorization Gate (#1011) at the
  actual writer boundary;
- use least privilege, idempotency, expected-old/CAS semantics where
  applicable, and post-write verification;
- fail closed on stale, incomplete, ambiguous, or unavailable evidence.

A recommendation is not maintainer approval. A completed checklist is not
proof of successful contribution. Progress is not completion.

## Privacy, community, and provenance

- Respect each project's own license, contribution policy, governance, and
  Code of Conduct.
- Keep public discovery separate from private contributor data and private
  communications.
- Never expose credentials, tokens, private messages, or security-sensitive
  reports in public output.
- Route security reports only through a project's verified private disclosure
  channel.
- Preserve upstream attribution and distinguish source repositories from
  continuity mirrors.
- Do not invent maintainers, mentors, open tasks, communication channels,
  availability, effort estimates, or funding terms.
- Keep FSA/OpenOS identity distinct from external communities and references.

## Delivery sequence

### Phase 0 — inventory and ownership

Audit existing repository/project inventories, graph contracts, contribution
docs, issue templates/labels, Code of Conducts, contact routes, accessibility
and localization systems, documentation generators, progress journals, and
checkpoint services. Produce a reuse matrix and identify missing/stale source
metadata.

### Phase 1 — offline contracts

Define versioned provider-neutral schemas and deterministic validators.
Build fixtures for complete, partial, stale, conflicting, inaccessible, and
unverified source data. Unit tests must not call providers.

### Phase 2 — read-only discovery

Connect existing GitHub/GitLab and other provider adapters to the canonical
project graph. Discover project documentation and contribution opportunities
without writing to providers. Require exact source URLs and provenance.

### Phase 3 — onboarding and progress

Generate onboarding paths from authoritative project instructions. Reuse
existing progress/checkpoint services and completion acceptance contracts.
Test interrupted, blocked, partial, failed, stale, and completed journeys.

### Phase 4 — profile and documentation

Publish human-readable contributor entry points in the source profile and
reusable organization-specific documentation only through their established
identity and publication boundaries.

### Phase 5 — optional gated actions

Consider prefilled issue creation or other narrowly scoped interactions only
after the global writer inventory and authorization gate are complete. Keep
them disabled by default and explicitly user-confirmed.

## Acceptance criteria

- One documented ownership map; no duplicate graph, registry, journal,
  checkpoint store, orchestrator, or authorization gate.
- Versioned schemas and offline tests cover valid and invalid records.
- Discovery covers non-code and code contribution modes.
- Every opportunity links to exact evidence and exposes freshness and
  completeness.
- Stale, unknown, partial, inaccessible, or conflicting information is not
  presented as verified.
- Matching is explainable and controlled by the contributor.
- Project-specific licenses, Code of Conducts, and governance are respected.
- Accessibility, localization, privacy, and attribution are validated.
- Read-only discovery proves zero provider mutations.
- End-to-end tests cover discover → orient → match → prepare → participate /
  track → report, including blocked, partial, stale, unavailable, and failed
  outcomes.
- Optional mutations remain denied until the canonical gate authorizes them.
- No live workflow dispatch, downstream mirror write, invitation, external
  publication, or deployment is implied by this design.

## Current implementation state

Implemented in [PR #1141](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1141):
version-1 local catalog validation, deterministic read-only filtering, CLI,
conservative sample catalog, and offline tests. PR #1141 remains draft and its
CI is being evaluated; no pass is claimed here.

The profile-level human-readable entry point is proposed in
[Interested-Deving-1896/Interested-Deving-1896#19](https://github.com/Interested-Deving-1896/Interested-Deving-1896/pull/19).
That profile PR is also draft. It does not imply that automated contributor
matching, assignment, invitations, or live provider discovery are available.

Not yet implemented: live provider discovery adapters, graph resolution,
Documentation Intelligence ingestion, contributor preference UI, progress
journal/checkpoint integration, profile README publication automation, and
complete lifecycle end-to-end verification. These require separate contracts
and evidence; this initial implementation does not claim them complete.
