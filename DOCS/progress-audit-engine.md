# Agnostic Progress Audit Engine

## Purpose

The Progress Audit evaluator answers which Full Pipeline readiness tier is supported by a normalized, revision-pinned evidence bundle. It is an offline decision evaluator, not a workflow controller.

It does not discover providers itself, access credentials, execute repository scripts, dispatch workflows, mutate repositories, or grant authorization. An eventual read-only collector must use the canonical inspection/evidence contracts and authenticate/admit evidence before supplying it to this evaluator.

## Current implementation status

The current implementation provides:

- a standard-library Python evaluator at `scripts/progress-audit.py`;
- a versioned input contract at `schema/progress-audit-input.schema.json`;
- deterministic unit tests at `tests/test_progress_audit.py`;
- exact-set coverage checks for stages, child workflows, stage contracts, workflow bindings, dispatch routes and writer routes;
- evidence revision, provenance, digest, completeness and freshness checks;
- fail-closed readiness decisions and explicit authority flags.

It is an offline core only. It is not yet registered in the canonical engine manifest (#1168), bound to Actions workflows under #1175, or connected to authenticated live collectors. Therefore it cannot currently produce an authoritative live readiness result for the actual Full Pipeline.

## Readiness tiers

The evaluator considers these tiers in order:

1. `audit_only`
2. `offline_simulation_ready`
3. `plan_ready`
4. `rehearsal_ready`
5. `live_candidate`

A failed prerequisite blocks all higher tiers. `live_candidate` is only a technical readiness recommendation. The report always states that authorization was not granted and no live run is permitted. `live_verified` is intentionally not produced by this offline evaluator; it requires a separately authorized run and independently admitted post-run evidence.

## Required checks

Every check must have status `passed` and at least one admitted, fresh evidence reference.

| Tier | Required check IDs |
|---|---|
| audit_only | `source_revision_pinned`, `graph_inventory_complete`, `contract_inventory_complete`, `binding_inventory_complete`, `dispatch_inventory_complete`, `writer_inventory_complete`, `dynamic_routes_resolved`, `evidence_fresh` |
| offline_simulation_ready | `offline_dag_tests_passed`, `negative_safety_tests_passed` |
| plan_ready | `plan_no_child_dispatch`, `plan_zero_mutations`, `mode_propagation_verified` |
| rehearsal_ready | `all_dispatch_routes_authorized`, `all_writer_routes_authorized`, `rehearsal_inputs_fail_closed`, `rehearsal_zero_mutations_proven`, `mirror_deferral_enforced`, `queue_inventory_complete`, `quota_capacity_verified`, `lease_serialized`, `protected_resources_reviewed` |
| live_candidate | `explicit_live_scope_present`, `live_writer_authorization_enforced`, `mirror_policy_allows_live`, `live_preconditions_verified`, `independent_postconditions_defined`, `cleanup_recovery_defined`, `capacity_reservation_verified` |

## Coverage contract

The input must provide expected and observed sets for:

- Full Pipeline stages;
- child workflows;
- stage contracts;
- workflow bindings;
- dispatch routes;
- actual writer routes.

Every pair must match exactly. Duplicate entries, missing or unexpected nodes, and unresolved dynamic dispatch routes block `audit_only`. The evaluator does not infer completeness from README totals or a workflow filename group.

## Evidence contract

Each evidence item requires:

- unique ID;
- admission state `admitted` from an external trusted evidence boundary;
- exact source revision matching the audited repository revision;
- source/provenance identifier;
- SHA-256 digest;
- timezone-aware observation timestamp;
- positive maximum age;
- explicit complete-coverage assertion.

The evaluator checks these fields but does not cryptographically authenticate the collector or admission decision. That trust must be established by the future adapter/evidence-admission integration. A digest alone is not source authentication.

## Usage

Run with a normalized JSON input bundle:

```sh
python3 scripts/progress-audit.py audit-input.json --output progress-audit-report.json
```

Or provide JSON on standard input:

```sh
cat audit-input.json | python3 scripts/progress-audit.py
```

Exit status is 0 when the input is structurally valid and a report is produced, even if readiness is blocked. Exit status 2 indicates malformed or invalid input. Read the report's `highest_eligible_tier` and per-tier blockers; do not treat process exit status 0 as readiness.

## Full Pipeline-specific blockers to revalidate

The existing FSA safety audit (#1011) records concerns including incomplete dispatch graph discovery, raw API/CLI routes outside common policy, a force path that may bypass dry-run, live defaults in critical-deploy/flush-sentinel paths, incomplete queue pagination, and non-atomic lease behavior. These are historical findings and must be rechecked against exact current revisions before any tier is promoted.

The current workflow distinction between cheap plan, real-DAG rehearsal and live execution is material. A rehearsal label is not evidence of zero side effects. The scheduled lifecycle path's live default must be treated as a blocker until policy and actual writer boundaries prove otherwise.

## Authority and integration boundaries

- #1168 remains the only engine registry.
- #1175 remains the engine-to-workflow binding authority.
- #1011 remains the only authorization authority.
- #962 remains the top-level lifecycle owner.
- #1136 remains the dispatch contract owner.
- Existing evidence, postflight, mutation-plan and writer-boundary assurance components remain authoritative.

No readiness report dispatches, authorizes, merges, deploys, mirrors, changes settings, or permits a run. A real run requires separate explicit operator authorization and a fresh #1011 decision bound to the exact immutable plan at each actual writer boundary.
