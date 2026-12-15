# Agnostic Quarantine Lifecycle

## Purpose and ownership

This offline foundation implements the three coordinated responsibilities proposed in #1566:

1. **Agnostic Quarantine** assesses a subject and produces a deterministic, evidence-backed quarantine plan.
2. **Agnostic Quarantining** checks whether an external #1011 decision is bound to that exact plan and reports whether a future executor handoff could proceed. It does not execute a provider operation.
3. **Agnostic Quarantined** observes verified state, review obligations, staleness, and release eligibility. It emits recommendations only; it never releases a subject.

These are three capability boundaries over one lifecycle, not three authorization authorities or three stores. #1011 remains the sole authorization authority; #962 owns end-to-end lifecycle acceptance; #1240 owns mutation coordination; #1237/#1248 own evidence identity and lifecycle semantics; #1168 owns canonical engine registration; #1175 owns workflow bindings; #1136 owns dispatch catalog/dispatch.

## Lifecycle

`discover → assess → plan → authorize → quarantine → verify → monitor/review → release-or-escalate proposal → reconcile/report`

The current implementation covers offline assessment, deterministic plan construction, external-authorization input validation, and report-only monitoring. There is deliberately no provider adapter or writer, so no quarantine or release can be applied.

## Contracts

- `schemas/agnostic-quarantine-subject.schema.json`: typed subject identity, provider capability snapshot, policy, revision-bound evidence and review metadata.
- `schemas/agnostic-quarantine-plan.schema.json`: deterministic plan identity, exact subject revision, controls, blockers, pending authorization and no-execution marker.
- `schemas/agnostic-quarantined-state.schema.json`: observed lifecycle state, verified/unverified controls, review and proposal-only release information.
- `scripts/agnostic_quarantine_engine.py`: standard-library-only deterministic planner and report-only lifecycle checks.

Credentials are represented only by references/identity. Never place token values, private keys, cookies, signed URLs, or other credential material in a subject, fixture, report, log, or artifact.

## Fail-closed rules

- Exact provider/host/namespace/resource/revision identity is mandatory.
- Provider isolation capability evidence must be explicit and revision-pinned.
- Evidence must be independently verified, SHA-256 identified, fresh, and bound to the exact subject revision.
- Unknown classifications, missing controls, stale/future evidence, unsupported capabilities, malformed timestamps, or incomplete evidence block the plan.
- The planner never authorizes itself. A proposal, severity, or assessment is not an #1011 decision.
- Authorization input must be one-time and bind the exact plan digest, subject identity, operation, controls, credential class, operation ID, expiry, and verified preconditions. This module only validates the supplied evidence; it does not mint an authorization or prove the authority's authenticity.
- Before authorization evidence is considered, the handoff validator recomputes the canonical plan digest from the provider snapshot, policy, exact subject identity, evidence digests, controls, and blockers. A syntactically valid but altered plan is rejected; malformed blocker collections are rejected before digest computation.
- Even a structurally valid authorization input does not execute anything. The result explicitly says `not_implemented_no_provider_writer`.
- A quarantine is successful only after independent read-back proves every required control. Partial success remains partial.
- Expiry, review deadlines, and release conditions never trigger automatic release. Release is a separate high-impact operation requiring its own exact #1011 authorization and independent verification.
- Unknown, stale, conflicting, partial, or unverified state remains visible and blocks release eligibility.

## CLI

```sh
python3 scripts/agnostic_quarantine_engine.py assess --input tests/fixtures/agnostic-quarantine-basic.json --now 2026-12-14T12:00:00Z
python3 scripts/agnostic_quarantine_engine.py quarantining-check --input plan.json --authorization authorization-evidence.json --now 2026-12-14T12:00:00Z
python3 scripts/agnostic_quarantine_engine.py monitor --input state.json --now 2026-12-14T12:00:00Z
```

No network calls, credentials, workflow dispatch, provider writes, settings changes, retention changes, or mirror propagation occur.

## Registry and workflow status

The three capabilities remain **pending/unregistered** until #1168 accepts the canonical manifest and registration criteria. No workflow binding is claimed; #1175 remains the owner of that decision. No workflow, dashboard, scheduler, dispatcher, quarantine database, evidence store, or authorization system is introduced here.

## Acceptance boundary

This branch supplies an offline contract and deterministic reference implementation. It does not claim live quarantine, provider enforcement, operational readiness, registry registration, workflow activation, production use, or acceptance under #962. A future executor requires a separate design, provider-specific capability proof, #1011 operation-bound authorization, #1240 writer-boundary recheck, independent postcondition read-back, and a separate authorization for release.
