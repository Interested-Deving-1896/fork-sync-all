# GitHub Pull Request ↔ GitLab Merge Request Interoperability

**Status:** versioned contract, deterministic plan-only planner, and fixture-driven read-only provider normalizers. No live PR/MR synchronization is enabled.

## Purpose

The PR/MR Interoperability Engine maps review-change objects between GitHub Pull Requests and GitLab Merge Requests. It is distinct from `git-platform-sync`: that workflow transfers Git repository refs and content; this engine manages collaboration objects and their metadata.

## Directions

| Direction | Source | Destination |
|---|---|---|
| `github_to_gitlab` | GitHub PR | GitLab MR |
| `gitlab_to_github` | GitLab MR | GitHub PR |

The two directions share one normalized operation contract and provider adapters. They do not imply equal authority. For FSA-owned repositories, GitHub remains canonical. A GitLab MR may be represented on GitHub only as a candidate PR/branch for review; it must never write directly to canonical `main`.

## Object identity and mapping

Every mirrored object has:
- immutable source platform, host, namespace, repository/project, and native object number;
- immutable source URL and source head SHA at observation time;
- explicit destination repository/project and source/target branch mapping;
- a stable correlation ID and idempotency key;
- a reciprocal counterpart link stored in the object description using a machine-readable marker;
- operation ID, policy version, observed timestamp, and a redacted provenance record.

Repository mapping is mandatory and exact. Do not infer destination repositories from matching names alone. Branch mapping must be explicit or verified to exist. Cross-fork PR/MR source branches require an accessible source project and a destination branch with the same commit; do not silently substitute a branch from another fork.

## Field mapping

| Shared field | GitHub PR | GitLab MR | Policy |
|---|---|---|---|
| title / description | title / body | title / description | Sync only under declared field ownership; detect concurrent edits |
| draft | draft | draft | Map when supported |
| lifecycle | open / closed / merged | opened / closed / merged | Preserve merged as distinct; never infer merge from closed |
| source / target | head / base refs | source / target branches | Require exact repository + branch mapping |
| labels | labels | labels | Map by configured name mapping; report unmapped labels |
| assignees | assignees | assignees | Resolve identities explicitly; otherwise report unsupported |
| reviewers | requested reviewers / teams | reviewer IDs | Resolve by stable account mapping; never guess usernames |
| milestone | milestone | milestone | Map only by explicit destination mapping |
| checks | status checks / checks | pipelines / approvals | Report evidence; never copy a green state as if destination-native |
| discussions | issue/review comments and threads | notes/discussions | Preserve links/references; copy only public, permitted content |
| merge policy | branch protection / merge queue | approvals / protected branches | Always native to the destination platform; never translate into automatic approval |

Platform-specific fields belong in namespaced extension objects. Unsupported fields must be reported, not dropped silently.

## Lifecycle semantics

- `open` maps to open.
- `draft` maps to draft/open-with-draft-marker where the destination supports it.
- `closed` maps to closed only when the source was closed without merge.
- `merged` is terminal source evidence; the counterpart is annotated with the source merge result but is not automatically merged.
- Reopening a source object does not automatically reopen a counterpart unless a separately approved lifecycle policy says so.

A counterpart's native approvals, checks, discussions, mergeability, and merge status remain authoritative on that platform.

## Conflict and loop prevention

1. Locate counterpart by stored immutable source identity and correlation marker, not title similarity.
2. Compare last synchronized source and destination snapshots.
3. If both sides changed a field since the last common snapshot, emit a conflict for manual review.
4. If the incoming event contains this engine's operation marker or the source SHA is already processed, suppress the echo.
5. Never use timestamps alone for last-write-wins.
6. Repeated identical requests must produce the same idempotency key and no duplicate object.

## Safety model

- Discovery and planning are read-only; dry-run is the default.
- Writes require explicit direction, repository mapping, allowlisted object scope, and separate provider write opt-ins.
- GitLab-to-GitHub writes create a candidate branch and PR only; never commit to canonical default branch.
- No counterpart is merged, approved, force-pushed, or deleted by this engine.
- Secrets are read only from protected runtime configuration and never enter plans, logs, artifacts, or provenance.
- Missing credentials, ambiguous identity mapping, inaccessible source branches, stale head SHAs, unknown lifecycle state, and API errors fail closed.
- Existing mirror workflows are not changed by this engine.

## Phased implementation

1. **Contract and planner:** versioned schema, mapping policy, deterministic plan-only CLI, fixtures and regression tests.
2. **Read-only adapters:** fixture-driven GitHub PR and GitLab MR response normalizers are implemented. They validate provider identity, repository path, branches, lifecycle state, and head SHA. They intentionally do not enumerate provider objects or make network requests; live read-only enumeration remains a separate integration step.
3. **Controlled counterpart creation:** create draft counterparts on mapped branches, attach reciprocal identity markers, and persist checkpoints.
4. **Metadata updates:** field ownership, identity resolution, label mapping, conflict detection and unsupported-field reports.
5. **Lifecycle and discussion references:** conservative state mapping and comment/thread link preservation.
6. **Orchestration:** webhook/scheduled discovery, replay, rate-limit handling, metrics and end-to-end tests.

## Initial end-to-end test matrix

- both directions normalize to the same provider-neutral contract;
- exact repository/branch mapping is required;
- repeated plans are deterministic and idempotent;
- echo markers prevent duplicate counterparts;
- concurrent edits yield conflicts;
- closed and merged are not conflated;
- draft state is preserved where possible;
- unmapped labels/users/milestones are surfaced;
- source checks and approvals are reported, not impersonated on the destination;
- dry-run cannot invoke a write API;
- no credentials or private discussion content enter output.

## Current implementation boundary

This FSA change adds the contract, deterministic plan-only planner, and fixture-driven read-only normalizers for both providers. It does not yet enumerate live PRs/MRs, verify destination branch existence through provider APIs, create or update live counterparts, subscribe to webhooks, synchronize comments, or alter `git-platform-sync`. Those capabilities remain gated on explicit repository/branch mappings, provider read integration, and a separately reviewed write path.

Related tracking: [FSA issue #1223](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1223).
