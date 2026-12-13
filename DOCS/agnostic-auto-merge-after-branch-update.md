# Agnostic Auto-Merge After Branch Update Engine (AAMABUE)

## Status

**Implementation slice: read-only readiness evaluator, versioned snapshot schema, offline tests.**
The engine is not registered in the canonical engine manifest, has no workflow binding, has no provider adapter, and has no merge writer. Its lifecycle remains pending. This document does not authorize live auto-merge.

## Boundary

AAMABUE evaluates whether an exact pull/merge-request revision is eligible to proceed to a *dry-run report*. It does not update branches, run CI, authorize mutations, select or invoke a merge writer, enqueue native auto-merge, or merge requests. It cannot perform provider writes.

The implementation deliberately does not register itself in a guessed engine-manifest location: issue #1168 owns the canonical registry contract, and #1175 owns workflow bindings. The current auto-merge workflow and provider merge paths remain unchanged.

## Input and invocation

The normalized input contract is [schema/aamabue-readiness.schema.json](../schema/aamabue-readiness.schema.json). It binds the update operation, request identity, source/target refs, expected and observed head/base SHAs, complete required-check inventory, protection/ruleset knowledge, review/CODEOWNERS status, and mergeability/draft/open state.

Run the evaluator locally or in an offline test harness:

```sh
python3 scripts/aamabue_readiness.py < snapshot.json
```

The output always includes:

- `eligible_for_live_merge: false`
- `write_capability: false`
- `merge_performed: false`
- `dry_run: true`

A `dry_run_eligible` decision is not authorization or permission to merge. It only means the supplied normalized snapshot satisfies this evaluator's declared readiness checks.

## Decision semantics

- `stale`: expected and observed revisions differ, or CI evidence is bound to a different head/base SHA. Recollect all mutable evidence.
- `unknown`: required evidence is missing, malformed, incomplete, inaccessible as represented by the adapter, or uses an unrecognized state. Unknown protection/ruleset/mergeability state also produces `unknown`.
- `blocked`: a known prerequisite is not satisfied (non-success required check, unsatisfied review/CODEOWNERS, conflict, draft, or closed request).
- `dry_run_eligible`: all supplied gates are known and satisfied for the exact revisions. No live merge is possible through this component.

Every required check named in the inventory must occur exactly once and conclude `success` for the exact observed head and base SHAs. The observed check inventory must match the declared required-check names exactly; missing, duplicated, or unexpected entries fail closed. Pending, queued, in-progress, failed, cancelled, timed-out, neutral, skipped, and action-required checks never count as green. Incomplete check discovery and unrecognized conclusions fail closed.

## Composition and future integration gates

- #962 owns the discover/plan/authorize/execute/verify/reconcile lifecycle.
- #1011 remains the sole authorization authority, enforced at the actual provider writer boundary.
- #1168 owns the single canonical engine registry; #1175 owns many-to-many workflow bindings.
- #1240 owns mutation planning/execution, idempotency and compensation.
- #1237/#1248 own operation identity and evidence contracts.
- #1059 owns preflight/postflight; #908 owns merge-strategy classification.
- Existing provider-specific adapters remain the only possible merge writers.

Before this capability can be considered fully wired, the canonical registry and binding contracts must be accepted; a read-only provider adapter must collect complete, paginated evidence; the current auto-merge workflow and script must be reconciled with this engine and #682; all checks must run against exact revisions; and a full-pipeline rehearsal must prove zero writes and zero merges. Only after independent review may a separately scoped #1011 activation authorization be considered.

## Explicit non-goals

No live auto-merge, direct merge, native auto-merge queue activation, workflow dispatch, branch update, branch-protection/ruleset change, secrets/tokens/permissions change, deployment, mirror write, branch deletion, or existing PR merge is implemented or authorized here.
