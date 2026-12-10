# Dedicated Branch Lifecycle Capabilities

## Purpose and ownership

The dedicated branch proposal is implemented as **eight branch-purpose capabilities plus one shared lifecycle coordinator**. They are not nine independent Git writers.

- The Agnostic Dedicated Feature Branch Engine (ADFB, #1465 / draft PR #1480) owns the guarded provisioning contract for a dedicated branch.
- This branch-lifecycle layer owns branch-purpose semantics, request validation, deterministic planning, lifecycle transition validation, and evidence requirements.
- Git Reference Management (#987) remains the intended provider-neutral ref authority.
- Branch Topology (#902) remains read-only relationship discovery; Branch Synchronization (#983) remains branch refresh planning.
- The Mutations Engine (#1240) owns immutable mutation plans, idempotency/replay, execution correlation, partial failure, and compensation planning.
- The Lifecycle Orchestration Engine (#962) owns the overarching discover → plan → authorize → execute → verify → reconcile/report lifecycle.
- #1011 remains the sole authorization authority. The branch engine never authorizes itself.
- #1168 remains the sole engine registry. No registry entry is added while its canonical manifest contract is unresolved; registration remains deferred.
- #1175 remains the workflow-binding authority. No new workflow or dispatch route is added by this offline foundation.

## Capability map

| Capability ID | Branch purpose | Contract boundary |
|---|---|---|
| `branch.chore` | Maintenance, housekeeping, dependency and formatting work | Isolated maintenance candidate; no protected-branch write |
| `branch.audit` | Audits, inventories, findings and evidence reports | Read-only content; findings do not authorize remediation |
| `branch.resolver` | Bounded remediation tied to a specific finding | Requires finding ID; cannot merge, deploy, or verify itself |
| `branch.verification` | Independent regression and acceptance evidence | Pins the exact candidate revision and a separate verifier |
| `branch.live-deploy` | Deployment candidate preparation | Candidate branch only; no deployment authority |
| `branch.runtime-state` | Declarative observed/desired runtime-state references | Stores artifact references only; no raw secrets or host-control channel |
| `branch.integration` | Assembly of reviewed, dependency-compatible branch inputs | Requires unique input refs and exact commit IDs |
| `branch.recovery` | Incident-linked rollback/recovery preparation | Requires incident and recovery-plan evidence; never executes rollback |
| `branch.lifecycle` | Shared coordinator for planning, evidence and state transitions | Coordinates specialist capabilities; is not itself a branch role or writer |

The first eight IDs select branch-purpose profiles. `branch.lifecycle` is the common coordinator and is included in each plan's capability set.

## Request and planning contract

The versioned request schema is `schemas/branch-lifecycle-request.schema.json`; the standard-library implementation is `scripts/branch_lifecycle_engine.py`.

Each request binds:
- a unique operation ID and canonical provider/owner/repository identity;
- an accountable owner and one branch-purpose role;
- exact base ref and base commit ID (40-character SHA-1 or 64-character SHA-256);
- a human-readable purpose and explicit retention policy/expiry;
- optional exact source revision and evidence references;
- role-specific references: finding ID, candidate revision, declarative runtime-state artifact, integration input refs, or incident/recovery plan.

Branch names are deterministic and collision-resistant. A stale base or existing target ref blocks the plan; an existing branch is never reused, reset, or silently renamed. Plans state `provider_write_performed: false` and `execution: not_authorized_plan_only`.

## Lifecycle and evidence

The coordinator validates state transitions without performing them. Transitions to authorization, creation, verification, completion, recovery, and archive require correlated evidence. Verification requires a separate verifier identity and exact observed/expected SHA equality. A failed or ambiguous operation is never promoted to success.

The intended end-to-end lifecycle is:

1. Discover the canonical repository and exact base/source revisions.
2. Validate the branch request and role-specific evidence.
3. Build an immutable, deterministic plan with retention and target identity.
4. Obtain a fresh #1011 decision bound to the exact plan before any future writer is called.
5. Delegate branch provisioning to ADFB through the canonical Git-reference boundary.
6. Read back the exact ref and commit ID independently.
7. Run the role-specific workflow only after its own authorization and workflow-binding requirements are satisfied.
8. Reconcile outcomes and preserve operation/evidence references; expire/archive only through a separately authorized cleanup lifecycle.

The current implementation stops at steps 1–3 and validates transition evidence offline. It does not call ADFB, GitHub, GitLab, or any provider.

## Safety invariants

- Audit is read-only; a finding is not remediation permission.
- Resolver branches are finding-linked and require independent verification.
- Verification is independent of the workflow that produced the candidate.
- A deploy branch never grants deployment permission.
- Runtime-state branches contain references to redacted declarative artifacts only; they are not host control channels and accept no secret/raw-state fields.
- Integration branches consume reviewed inputs pinned to exact commits.
- Recovery branches prepare evidence-backed recovery candidates; a new #1011 decision is required for any actual recovery mutation.
- Branch retention metadata does not authorize deletion.
- No branch capability can merge, auto-merge, force-push, delete, dispatch, change settings, access credentials, deploy, publish, release, mutate runtime state, or propagate mirrors.

## Validation

Run the offline suite:

```sh
python3 -m unittest discover -s tests -p 'test_branch_lifecycle_engine.py' -v
```

These tests use local fixtures only. They do not establish provider compatibility, workflow binding, live branch creation, live verification, or production readiness.

## Deferred integration gates

1. Merge/review of ADFB #1480 before depending on its implementation as a shared code path.
2. Canonical engine manifest contract and registration through #1168.
3. Explicit workflow ownership and binding through #1175.
4. Verified Git Reference Management implementation under #987.
5. Exact operation/evidence contracts from #1237/#1248 and mutation/lifecycle ownership under #1240/#962.
6. Independent writer-boundary coverage and enforcement evidence under #1326/#1352.
7. Separate #1011 authorization for any live target-repository branch creation, workflow dispatch, runtime mutation, deployment, rollback, cleanup, merge, release, or mirror propagation.

Until those gates are satisfied, these capabilities are an offline implementation foundation, not operationally registered or live-enabled engines.
