# Agnostic PR/MR & Issues to Umbrella Commit Finalization Engine

**Status:** offline contract/planner foundation; pending, unregistered, and non-operational.

**Short ID:** umbrella-change-finalization  
**Tracked capability:** #1527  
**Related owners:** #1312 (commit incorporation/consolidation), #1194 (issues/discussions and PR↔branch lifecycle), #971 (PR stacks), #1223 (PR↔MR interoperability), #1011 (authorization).

## Purpose and boundary

The engine coordinates a deliberately selected set of related pull requests, merge requests, commits and issues into one reviewable umbrella change set for an explicit target branch. It owns relationship-aware planning and finalization reconciliation—not provider writes.

It does not mean “merge every open PR/MR” or “close every issue that mentions a commit.” The selected scope must be explicit, and relationships must be typed, verified and evidence-backed. Unrelated records remain excluded.

## Lifecycle

1. Discover normalized records and prove inventory/pagination completeness.
2. Associate only through verified explicit relationships; do not use title similarity or loose mentions.
3. Build a deterministic immutable plan for exact source identities, target identity, refs and SHAs.
4. Evaluate applicable required checks, approvals, mergeability, dependencies and conflicts. Missing, skipped, pending, stale or unknown evidence is not success.
5. Delegate any future incorporation to existing specialist owners and require a separate operation-bound #1011 authorization at the actual writer boundary.
6. Independently verify target postconditions against exact target identity/ref/SHA and evidence.
7. Propose issue closure only when explicit completion criteria and verified target incorporation both exist. A proposal is not authorization.
8. Report selected/excluded records, blockers, unknowns, evidence and reconciliation outcomes.

## Ownership and reuse

| Concern | Owner |
|---|---|
| Commit/source-target incorporation plan and postconditions | #1312 |
| Issue identity, lifecycle and provider-native issue semantics | #1194 |
| PR stack DAG and integration planning | #971 |
| Cross-provider PR/MR identity and loop prevention | #1223 |
| Merge strategy classification | #908 |
| Mutation plan/execution/idempotency/partial failure | #1240 |
| Global authorization | #1011 |
| Lifecycle | #962 |
| Operation identity/evidence | #1237/#1248 |
| Preflight/postflight | #1059 |
| Canonical engine registry | #1168 |
| Workflow bindings | #1175 |

No parallel provider adapter, merge engine, issue engine, dispatcher, registry, writer or evidence journal is introduced.

## Current implementation

- `scripts/umbrella_change_finalization.py`: standard-library-only deterministic planner; consumes normalized snapshots and performs no network/provider calls.
- `schema/umbrella-change-set.schema.json`: versioned snapshot contract.
- `tests/test_umbrella_change_finalization.py`: deterministic, fail-closed, association and issue-reconciliation tests.

Run locally:

```bash
python -m unittest tests/test_umbrella_change_finalization.py
python scripts/umbrella_change_finalization.py < snapshot.json
```

The planner emits `writes_performed: false` in every result. It is not a provider integration and cannot merge, create commits, update refs, mutate PR/MR state or close issues.

### Fail-closed planning details

- PR/MR records must identify exact base/head refs and 40- or 64-character base/head SHAs. The base ref must equal the selected target ref, and a source base SHA that differs from the selected target base SHA is blocked as stale. Commit records require an exact source ref and SHA.
- Dependency edges are directional: selecting a dependent includes its verified prerequisites, but selecting a prerequisite does not pull in every downstream dependent.
- A verified `conflicts_with` edge blocks the plan only when both conflicting records are explicitly selected.
- Target-incorporation evidence must name exactly the selected change records (PRs/MRs and commits); extra or missing IDs do not prove the postcondition.
- The plan digest is deterministic for canonical input. Repeating identical inputs reproduces the same digest; changing source/target evidence changes the digest. Durable replay rejection and operation-journal persistence remain owned by #1237/#1240 and are not implemented by this stateless planner.

## Issue reconciliation rule

A linked issue remains open by default. A closure proposal is emitted only if:
- the issue is connected by a verified explicit `closes_issue` relationship;
- non-empty completion criteria are supplied; and
- an independent target-incorporation evidence object matches the exact target provider, repository, ref, expected pre-change base SHA and resulting target SHA, and names every selected change record. The verified relationship graph is also checked for dependency cycles; dependency order is emitted explicitly.

Even then, the output is only `propose_close_after_separate_authorization`. Actual closure requires a separate exact-scope #1011 decision and the #1194 specialist writer.

## Deferred work and limitations

- No live GitHub/GitLab inventory or provider adapters.
- No merge, commit creation/push, branch update, PR/MR update, issue close/reopen, workflow dispatch or engine activation.
- No canonical #1168 registration or #1175 workflow binding.
- The normalized snapshot contract is an initial foundation; production evidence verification, provider-specific capability mapping and writer-boundary conformance remain future separately authorized work.

See #1527 and the #1011 authorization addendum for the exact bounded scope.
