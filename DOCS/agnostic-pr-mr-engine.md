# Agnostic PR/MR Engine

## Purpose

The Agnostic PR/MR Engine makes an isolated operation branch the mandatory workspace and review boundary for FSA-managed change-producing work. It applies to planning artifacts, dry-run reports, generated files, source/configuration/documentation/workflow changes, tests, and proposed mutation plans.

**Invariant:** protected/default/base branches are read-only to this engine. Every durable work product is bound to one operation ID, repository, source revision, operation branch, head revision and PR/MR identity (or an explicit bootstrap request).

## Distinct responsibilities

- This engine: branch-bound operation context, work-product binding, deterministic offline plans and lifecycle transition validation.
- #1223: GitHub PR ↔ GitLab MR interoperability, counterpart mapping and loop prevention.
- #1297: architecture/hardware PR/MR qualification.
- #1011: sole global/scoped authorization authority.
- #1240: canonical mutation plan/execution/idempotency/partial-failure/compensation owner.
- #1237/#1248: operation identity, evidence and verification.
- #962: top-level operation lifecycle.
- #1059: Preflight/Postflight.
- #1168: sole engine registry; registration remains pending until its manifest path/schema is authoritative.
- #1175: workflow bindings.
- #1326/#1352: enforcement and writer-boundary assurance.
- Existing PR Gate / CI Required remains the required-check authority.

## Workflow

1. Obtain a scoped operation request and exact source repository/ref/SHA.
2. Prepare a dedicated operation branch using the existing authorized provider/mutation path. Branch creation is a provider mutation and requires fresh #1011 authorization; the engine does not create branches.
3. Verify branch identity and exact head SHA. Only then may FSA-managed planning and dry-run work begin.
4. Persist every durable work product to the operation branch and bind it to the operation ID, source SHA, head SHA, path and digest.
5. Stage source changes and tests on that branch. Run normal PR/MR validation.
6. Open/update the PR/MR through the existing provider/interoperability owner with its own scoped authorization.
7. Review, merge and post-merge verification remain separate operations under existing authorities. A PR/MR or green checks do not grant merge permission.

## Offline contract

`scripts/agnostic_pr_mr_engine.py` provides:
- workspace identity validation;
- safe repository-relative work-product path and operation binding checks;
- deterministic plan generation;
- explicit lifecycle transition validation;
- a target-ref assertion for branch-contained writes;
- Markdown plan rendering.

It intentionally has no provider SDK, network client, credential reader, branch writer, PR/MR writer, dispatcher, merge function or executor. It returns `execution=offline_plan_only` and `side_effects=none`.

## Important interpretation

"All work only in PR/MR branches" is the policy target for **FSA-managed change-producing work**, not a claim that independent human activity or every existing FSA writer is already controlled. Read-only observation may inspect the base branch/provider state; durable output must be placed on the operation branch. The bootstrap branch/PR/MR operations are themselves separately authorized provider mutations, not exceptions that allow arbitrary work elsewhere.

This first implementation is a contract and offline validator, not global enforcement. Global enforcement requires a complete writer inventory, integration of every writer and alternate route, negative bypass tests, and independent exact-revision evidence under #1326/#1352. Do not register the engine while #1168 remains unresolved.

## Lifecycle

`requested → branch_prepared → planning → dry_run → changes_staged → validation_pending → reviewable`

Terminal or review outcomes are `merged_verified`, `closed`, or `blocked`. Transitions are validated, never executed by this module. Branch preparation requires an external #1011 decision reference; `merged_verified` requires external verification evidence.

## Safety

The module rejects requests for merge, dispatch, release, publication, deployment, settings/secrets/credential writes, cancellation, deletion, force-push and mirror writes. These operations remain outside its authority and must be routed through their existing owners and fresh writer-boundary authorization.
