# Agnostic Remaining Blockers To Genuine End-To-End Operation Engine

Issue: [#1554](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1554)

## Purpose

This engine evaluates whether a declared outcome has a complete, evidence-backed operational path. It identifies the remaining blockers, warnings, unknowns, accepted limitations, and resolved stages, then derives ordered next steps from each finding's owner, authority, dependency, and resolution criterion.

It is deliberately separate from provider inventory, operation identity/proof, workflow orchestration, task scheduling, and authorization. It consumes captured evidence and reuses existing FSA evidence contracts; it does not become another source of truth.

## Lifecycle model

Every input declares all eight stages:

1. `specification`
2. `implementation`
3. `registration`
4. `binding`
5. `prerequisites`
6. `authorization`
7. `execution`
8. `postconditions`

Each stage identifies whether it is required, the evidence references, owner, authority, optional dependency, and resolution criterion. Evidence records carry a stable ID, verification status, observation time, source reference, scope, optional revision/expiry, and verifier.

The evaluator reports `evidence_complete=true` when every required stage has declared evidence that is marked verified, fresh, correctly scoped, and bound to the exact outcome revision wherever `revision_required=true`. It deliberately always returns `end_to_end_ready=false` in this offline phase: verifier identity and evidence authenticity are caller-supplied and are not authenticated by this evaluator. Evidence completeness is not genuine operational proof.

## Classifications and fail-closed behavior

- `blocking`: required evidence is missing, failed, denied, skipped, pending, stale, expired, or mismatched.
- `unknown`: evidence is unavailable, unverified, missing by reference, from the future, lacks provenance/verifier details, or is contradictory.
- `warning`: a non-required stage has no evidence and no accepted limitation.
- `accepted-limitation`: a non-required stage has an explicit accepting authority and rationale.
- `resolved`: every referenced evidence item is declared verified and passes the stage's freshness, scope, revision, and structural provenance-reference requirements; the offline evaluator does not authenticate the verifier.

A skipped check is never a pass. An optional limitation without separately verified acceptance evidence is not classified as accepted. Workflow definition without an invocation is not execution evidence. An invocation is not proof of postconditions. Missing evidence never becomes success. Contradictory verified/failed observations remain unknown until reconciled.

The `--as-of` timestamp is mandatory so the same input and assessment time produce deterministic results. Timestamps must include a timezone. A stage can set `max_age_seconds` and an evidence item can set `expires_at`.

## Safety and authority boundaries

- Offline input only: the evaluator performs no network requests and reads no provider state.
- No provider mutations, imported automation execution, dispatch, merge, credential changes, deployment, publication, or mirror propagation.
- Secret-bearing input fields are rejected. Do not include token, password, private-key, cookie, or authorization-header values; use safe reference names in the source evidence outside this report.
- The engine cannot grant authorization. #1011 remains the sole global authorization authority; a denied or pending decision remains a blocker.
- #1168 remains the sole canonical engine-registration authority.
- #1175 remains the authority for actual workflow/API binding and management capability declarations.
- The engine lifecycle is hard-coded to `pending` until canonical registration and operational binding are independently verified. An outcome assessment cannot promote the engine itself.

Each finding retains its evidence IDs and per-record freshness metadata (`status`, `observed_at`, optional `expires_at`, exact `revision`, and `scope`) so a reviewer can inspect why evidence is fresh, stale, expired, or mismatched. The evaluator emits limitations with every report so a locally complete evidence set cannot be mistaken for provider-wide or project-wide completion. The caller-supplied `verified` status and verifier name are not trust anchors; the accepted verifier policy, independent source authentication, and live provider read-back must be supplied by the owning evidence/verification authorities before a genuine end-to-end claim is possible.

## Input contract

The versioned input contract is [`schema/end-to-end-readiness.schema.json`](../../schema/end-to-end-readiness.schema.json). All eight stage records are required in the input, even when a stage is marked optional for a particular outcome.

A minimal stage record resembles:

```json
{
  "stage_id": "implementation",
  "required": true,
  "revision_required": true,
  "owner": "implementation-engine",
  "authority": "repository-maintainer",
  "dependency": "specification",
  "resolution_criterion": "Verify implementation at the declared revision.",
  "evidence_refs": ["implementation-checks"]
}
```

A caller-declared verified evidence record must include `evidence_id`, `status: "verified"`, timezone-aware `observed_at`, `source_ref`, `scope`, and `verifier`. If the stage requires a revision, `revision` must equal `outcome.revision`.

## Running locally

```sh
python3 scripts/agnostic-end-to-end-readiness.py \
  --input readiness-input.json \
  --as-of 2026-12-13T18:00:00Z \
  --output readiness-report.json
```

Exit codes: `0` means all required stages have evidence-complete findings for the declared scope/revision/time (not that the outcome is operationally proven); `1` means the assessment is blocked or unproven; `2` means the input or invocation is invalid.

Run the offline regression suite with:

```sh
python3 -m unittest tests/test_agnostic_end_to_end_readiness.py
```

## Integration sequence

1. Keep this implementation and its offline contract isolated while #1168 and #1175 remain unresolved.
2. After #1168 accepts the canonical engine record, consume that manifest without creating a second registry.
3. After #1175 accepts a real entrypoint and binding contract, add binding evidence from actual invocation and exact-revision postconditions.
4. Consume #1011 decisions as evidence only; never duplicate or override its authority.
5. Consume the revision-pinned postcondition evidence contract/evaluator proposed in [#1558](https://github.com/Interested-Deving-1896/fork-sync-all/pull/1558), under the broader integration capability tracked by #1557. Do not reimplement its postcondition evaluator; translate its verified/failed/partial/ambiguous/stale/inaccessible/unsupported/unverifiable outcomes into the `postconditions` stage evidence contract without losing distinctions.
6. Reuse the shared operation/evidence and provenance contracts (#1237/#1314, #1318) and existing lifecycle/continuation capabilities (#1248/#1319) when their schemas are accepted.
7. Add provider collectors only through existing read-only adapters, with pagination, freshness, redaction, and exact-revision tests. Do not add network access to this offline evaluator.

## Current delivery status

The evaluator, versioned input schema, offline fixtures, and this contract are proposed in the draft implementation PR for #1554. The engine is not canonically registered, not bound to a live workflow/API entrypoint, and not operational end-to-end. Passing offline tests establishes only deterministic evidence classification against fixtures; it does not authenticate the evidence or prove readiness.
