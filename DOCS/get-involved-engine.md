# Get Involved Engine

**Status:** Initial offline core implemented on a feature branch; provider discovery and onboarding integrations remain future phases. Tracked in [issue #1139](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1139).

## Scope and ownership

The Get Involved Engine is a provider-neutral discovery and onboarding domain
service. It does not own a second project registry, graph, orchestration
system, progress journal, checkpoint store, or authorization gate.

| Existing authority | Responsibility reused |
|---|---|
| FSA Stack Linkage / Graph Engine (#1029) | Project, repository, upstream, mirror, team, and dependency identity |
| Documentation Intelligence (#1128) | Read authoritative contribution docs and onboarding instructions |
| End-to-End Verification (#962) | Evaluate defined workflow acceptance criteria |
| Progress and Checkpoint services (#1126) | Lifecycle events and immutable evidence references |
| Global Control Plane / Authorization Gate (#1011) | Sole authority for any future mutation |
| Existing provider adapters | Read-only metadata retrieval when a later adapter is authorized |

## Contributor lifecycle

Discover → Orient → Match → Prepare → Participate → Track → Grow.

Contribution modes include code, testing, triage, review, documentation,
translation, design, accessibility, packaging, build systems, infrastructure,
operations, support, community, outreach, mentorship, and research. A mode
being supported does not mean a live task is available.

## Offline catalog contract

The first implementation uses a versioned JSON snapshot with stable project
and opportunity IDs, provider and canonical project URL, contribution mode,
title, exact source URL, skills, prerequisites, explicit status, evidence
freshness, completeness, observation timestamp, and source revision.

The initial catalog at config/get-involved.json is deliberately conservative:
its single entry is a contribution guide, not a claim that a task is open.
The source revision pins the documentation snapshot used for that entry.

Validate and query the local snapshot:

    python3 scripts/get-involved.py validate --input config/get-involved.json
    python3 scripts/get-involved.py discover --input config/get-involved.json
    python3 scripts/get-involved.py discover --input config/get-involved.json --mode documentation

The CLI performs no network requests and has no provider write operations.
Discovery displays only opportunities whose status is explicitly open, whose
evidence is current, and whose evidence is complete. Use --include-unavailable
to inspect other states without promoting them to available.

## Safety and evidence

- Local snapshots only; no GitHub/GitLab calls in the offline core.
- No issue creation, comments, assignment, invitation, messaging, publication,
  repository mutation, workflow dispatch, or mirror propagation.
- Unknown, stale, partial, unavailable, and closed records are not shown as
  open opportunities.
- Current evidence requires a source revision and ISO-8601 observation time.
- URLs must be absolute HTTPS URLs without embedded credentials.
- Contributor preferences are not persisted or inferred by this component.
- Any future provider mutation remains disabled by default and must pass through
  the one canonical Global Authorization Gate (#1011) at the writer boundary.

## Implementation status

Implemented: version-1 local catalog validator, deterministic read-only
filtering, CLI, and offline tests.

Not yet implemented: live provider discovery adapters, graph resolution,
Documentation Intelligence ingestion, contributor preference UI, progress
journal/checkpoint integration, profile publishing automation, and complete
lifecycle end-to-end verification. These require separate contracts and
evidence; this initial implementation does not claim them complete.
