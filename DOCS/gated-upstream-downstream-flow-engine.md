# Gated Upstream–Downstream Flow Engine

## Decision

Fork-Sync-All should have a dedicated **Gated Upstream–Downstream Flow Engine**
(GUF Engine), implemented on the same provider-neutral operation contract used
by the Fleet Engine and other domain engines.

This is not a second general-purpose fleet coordinator. The Fleet Engine
coordinates portfolio work; the GUF Engine owns directed repository-flow
semantics: upstream promotion, downstream distribution, reverse contribution,
peer transfer, and divergence reconciliation.

The key rule is:

> A newer commit, newer timestamp, larger branch, or successful provider API
> call does not make a repository authoritative.

Authority is explicit, scoped, evidence-backed, and independent of direction.

## Why both an engine and a shared contract are needed

A shared contract alone would leave every engine to reimplement source
authority, provenance, approvals, checkpoints, and recovery. That creates
inconsistent safety rules.

A dedicated engine alone would create a special synchronizer that could drift
from Fleet, GitFS, Commit, PR, project-creation, and provider-adapter behavior.

Therefore:

- The **shared operation contract** defines the lifecycle and evidence
  vocabulary for every engine.
- The **GUF Engine** implements the directed-flow policy and reconciliation
  rules.
- **Provider adapters** translate the contract to GitHub, GitLab, Gitea,
  Forgejo, Codeberg, or local Git without owning policy.
- The **Fleet Engine** schedules and coordinates GUF work but does not bypass
  its gates.
- Existing specialist engines retain their domains: Commit Engine creates
  reviewed commits; PR Engine proposes reviewable changes; GitFS Engine
  provides repository-backed filesystem views; verification engines establish
  postconditions.

## Flow modes

| Mode | Direction | Meaning | Default |
|---|---|---|---|
| `forward` | authority → consumer | Promote approved canonical changes to registered downstreams | Plan only |
| `reverse-proposal` | downstream → authority | Package downstream changes as a contribution to the declared owner | Proposal/PR only |
| `lateral-proposal` | peer → peer | Transfer selected content between peers with explicit ownership and path policy | Proposal only |
| `reconcile` | compare both directions | Detect divergence, classify commits and paths, and produce a conflict-aware plan | Read-only |
| `adopt-authority` | explicit authority transition | Change the authoritative owner for a scoped domain | Denied absent separate governance approval |

Reverse flow is not a reverse mirror. It is a contribution path. A downstream
must not write directly into an upstream default branch merely because it has
new commits.

## Shared operation contract

Every engine operation should expose a compatible envelope containing:

- `contract_version` and `operation_id`: versioned identity and idempotency.
- `engine` and `capability`: responsible domain engine and requested action.
- `mode`: audit, plan, or execute; audit/plan are non-mutating.
- `direction`: forward, reverse-proposal, lateral-proposal, reconcile, or
  adopt-authority.
- `source` and `destination`: provider, host, namespace, repository, ref,
  immutable commit/object identity, and discovered relationship.
- `authority`: named owner, scope (repository/ref/path/artifact), evidence,
  validity, and policy revision.
- `provenance`: origin, parent/derived-from relationship, commit ancestry,
  artifact checksums, and discovery source.
- `ownership`: path-level ownership and protected/excluded path rules.
- `evidence`: observed refs, compare results, pagination completeness,
  timestamps, API outcome classification, and evidence freshness.
- `plan`: exact changes, included/excluded paths, conflict list, preconditions,
  postconditions, and expected side effects.
- `authorization`: policy decision, approval identities, approval scope,
  expiration, and required checks.
- `execution`: adapter, bounded concurrency/retry budget, checkpoint,
  cancellation, and recovery data.
- `verification`: observed resulting refs/PR/artifact and independent
  postcondition result.
- `result`: completed, partial, blocked, denied, failed, unknown, or
  cancelled; never coerce unknown into success.

An engine may extend this envelope, but must not weaken required fields or
reinterpret another engine's authority.

## Authority and path ownership

Authority is a graph, not a single repository-wide boolean. One repository may
be authoritative for reusable engine code while another owns profile content,
consumer configuration, generated artifacts, or release assets.

Each edge must identify:

1. source and destination repository identities;
2. direction and allowed flow modes;
3. owner and authority evidence;
4. path/ref/artifact scope;
5. include and exclude rules;
6. whether the destination is a mirror, fork, delegated publisher, consumer,
   external upstream, or peer;
7. review and approval requirements;
8. conflict policy and expected verification.

The registry must distinguish repository placement, fork ancestry, provenance,
content ownership, and permission to mutate. Membership in a mirror/fork list
does not grant write access.

If authority or ownership is unknown, conflicting, stale, or incomplete, the
edge is unresolved and non-writable. There is no automatic authority election
from commit timestamps, default branch names, GitHub fork flags, or repository
position.

## Required gates

1. **Discover:** resolve both endpoints and their provider identities. All
   paginated scans must be complete; API errors remain errors.
2. **Classify:** determine topology, ancestry, authority, content ownership,
   protected refs, and path-level scope.
3. **Compare:** use immutable commit IDs and merge bases; detect unrelated
   histories, force-pushes, deleted refs, binary conflicts, and divergent
   changes.
4. **Plan:** produce a deterministic, reviewable plan with exact refs, paths,
   checksums, conflicts, and expected postconditions.
5. **Policy:** enforce allowlists, deny rules, protected paths, single-writer
   ownership, freshness, and operation-specific risk classification.
6. **Authorize:** require an explicit approval for the exact plan digest,
   endpoints, direction, refs, and path scope. Approval expires when any of
   these change.
7. **Execute:** use least-privilege provider adapters, idempotency keys,
   bounded retries, checkpoints, cancellation, and no force by default.
8. **Verify:** independently inspect the destination state and prove the
   intended postconditions.
9. **Record:** retain provenance, actor/runner, policy revision, approvals,
   plan digest, API outcomes, verification evidence, and partial failures.

A provider accepting a request is not completion. A created PR is not a merged
change. A merged PR is not proof that every expected artifact or mirror was
updated.

## Hard-deny conditions

- Unknown or conflicting authority/ownership.
- Incomplete endpoint discovery, pagination, or compare evidence.
- Unrelated histories without an explicitly reviewed import policy.
- Unreviewed force-push, branch deletion, tag replacement, or destructive
  mirror operation.
- Protected or excluded path overlap.
- Stale evidence or changed refs after approval.
- Missing, expired, or mismatched approval.
- A destination that is not the declared endpoint.
- An unclassified provider outcome or failed postcondition.
- A request to reverse-publish content owned by a delegated or external party.

Dry-run is the default and cannot be overridden by a force flag. Unknown
provider outcomes stop retries until the destination is re-read and reconciled.

## Integration with existing FSA engines

| Engine/subsystem | GUF integration |
|---|---|
| Origins / source registry | Supplies declared upstreams, provenance, and source evidence; does not itself grant write authority |
| Fleet Engine | Schedules and coordinates plans; consumes GUF policy and verification outcomes |
| Fork/Sync Engine | Becomes a forward-flow adapter/capability under GUF gates |
| Mirror Engine | Uses explicit one-way edges and path/ref policies; no implicit reverse writes |
| GitLab / forge adapters | Implement transport only; share identical policy and result semantics |
| Commit Engine | Produces local/review-branch commits after an approved plan |
| Pull Request Engine | Publishes reverse proposals and reviewable promotion requests |
| GitFS Engine | Supplies immutable revision views and provenance-aware content access |
| Project Creation / Template Engine | Records derived-from provenance and template ownership on new repositories |
| Verification / Audit / Accountability | Independently verifies postconditions and records actor/runner responsibility |
| Full Pipeline Workflow Group | Runs discover → classify → compare → plan → policy → authorize → execute → verify → record |

## Existing implementation audit: important gaps

The current code already has useful pieces, but they are not yet a complete
GUF implementation:

- `scripts/sync-fsa-forks.sh` compares the canonical source with configured
  downstream forks and can open downstream PRs. Its current implementation
  also contains an `auto_merge: true` path. That is not sufficient for the
  proposed exact-plan approval and verification contract; it must be disabled
  or brought under the new gate before being treated as compliant.
- `scripts/includes/fsa-node-identity.sh` detects source, mirror, and
  downstream-fork positions and exposes broad capability predicates. Position
  detection is useful evidence, but an environment override or node role must
  never be treated as mutation authorization.
- Existing mirror scripts include direct mirror/push behavior. Any operation
  equivalent to `git push --mirror` needs explicit ref-deletion, force-update,
  and destination-ownership analysis before it can be admitted to GUF execution.
- `DOCS/readme-subsystem.md` already establishes a valuable single-writer
  pattern and a reviewed proposal-upstream path. Preserve and reuse that
  ownership model rather than introducing a competing reverse-sync edge.
- `DOCS/fleet-engine.md` already separates identity, placement, provenance,
  content ownership, and operation authority, and is the correct shared
  control-plane foundation.

These findings are an audit of the current source, not a claim that live
provider state or every workflow invocation has been exhaustively verified.

## Delivery phases and definition of done

| Phase | Deliverable | Acceptance evidence |
|---|---|---|
| 0 — contract | Versioned envelope, authority graph, flow modes, deny-by-default semantics | Schema and negative tests |
| 1 — inventory | Read-only inventory of all existing sync/mirror/import/promotion paths | Complete source map, unresolved records retained |
| 2 — planner | Deterministic compare and flow plans | Fixtures for ahead/behind/diverged/unrelated/force-pushed/deleted refs |
| 3 — adapters | GitHub/GitLab/local Git adapters using the same contract | Contract conformance tests; no provider-specific policy |
| 4 — proposals | Reverse/lateral proposal branches and PR/MR generation | Exact-plan digest and review-required behavior |
| 5 — guarded execution | Forward delivery and approved promotion | Explicit approval, no implicit force, checkpoints and recovery |
| 6 — fleet integration | Scheduling, observability, accountability, and mirror-chain reconciliation | End-to-end tests across canonical and disposable fixtures |

The engine is not production-ready until the complete writer inventory is
known, every writer uses the shared contract or is explicitly quarantined,
negative tests prove hard-deny behavior, and disposable end-to-end tests prove
both forward delivery and reverse proposal without mutating protected live
repositories.

## Initial operating posture

The initial implementation must be read-only and plan-only. Existing live
mirror workflows are not automatically authorized by this design. Do not
dispatch them, retry them, change settings, write to mirrors, or alter
protected branches as part of contract adoption. Promote each legacy writer
only after its behavior is inventoried and its gates are tested.
