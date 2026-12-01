# FSA Enforcement & Verification Engine

Related issue: [#1326](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1326)

## Purpose

The Enforcement & Verification Engine ensures approved requirements are enforced at the actual protected writer boundary, then independently verifies resulting state using fresh, attributable evidence. Enforcement and verification are separate capabilities: an authorization decision is not proof that a writer enforced it, and a writer acknowledgement is not independent proof that the intended state exists.

## Ownership

- #1011 remains the sole Global Authorization Gate.
- #1254 provides policy evaluation consumed by #1011.
- #1240 owns immutable mutation plans, execution correlation, idempotency, and partial-failure/compensation handling.
- #962 owns the overarching lifecycle and orchestration.
- #1272 owns assurance artifacts, evidence contracts, readiness, and reviewability.
- Domain engines and provider adapters retain actual writer boundaries and domain registries.
- Existing audit/monitoring systems remain authoritative for durable records.

This engine coordinates evidence and assessment. It does not create a second authorization gate, mutation engine, scheduler, provider registry, or audit journal.

## Enforcement protocol

1. Inventory every protected writer and alternate path for the operation, including API/GraphQL, CLI, shell, workflow, CI, fallback transport, force-flag, and downstream paths where relevant.
2. Resolve a deterministic operation plan and exact provider/instance/resource/action scope.
3. Obtain a fresh #1011 decision bound to caller, credential class, plan digest, target, inputs, policy revision, and expiry.
4. Revalidate the decision, plan, preconditions, target identity, and provider-native protections immediately at the actual writer boundary.
5. Fail closed if the guard or provider protection is absent, unavailable, stale, or mismatched.
6. Record coverage and evidence references; report gaps rather than silently repairing them.

## Independent verification protocol

1. Read back postconditions through a separate read-only observation path wherever possible.
2. Bind every observation to operation ID, plan digest, provider/instance, target, expected state, source revision, collector, timestamp, and freshness window.
3. Distinguish independent readback from writer-reported status, provider status, and test evidence.
4. Treat stale, missing, contradictory, wrong-target, partial, unavailable, malformed, and unredacted evidence as unverified.
5. A verified report is an assessment only. It always records protected_action_permitted=false.

If an independent path is unavailable, report writer-reported evidence and an unverified result. Do not promote a success response into independent verification.

## Contracts and initial implementation

- schemas/enforcement-assessment-v1.schema.json defines scope-bound enforcement state and per-writer coverage. It fixes authorization authority to #1011 and protected_action_permitted=false.
- schemas/verification-report-v1.schema.json defines operation-bound observations and separates the verification result from permission to perform protected actions.
- fsa_assurance/verification.py implements a pure offline evaluator. It performs no provider I/O, filesystem I/O, authorization, or mutation.
- tests/test_enforcement_verification.py covers fresh independent readback, writer-acknowledgement rejection, skipped status, target mismatch, expiry, duplicate observations, and redaction.

The initial evaluator requires at least one fresh independent successful readback and exact operation/plan/provider/instance/target binding. It fails closed on all non-success observations and always returns protected_action_permitted=false. It consumes evidence; it does not fetch or authenticate evidence sources and is not a substitute for schema validation.

## Production boundary

This initial contract/evaluator phase performs no live writes and does not activate production enforcement. Writer-boundary integration requires a complete read-only inventory, negative bypass tests, independent review, exact-head CI, and separately scoped authorization. Production activation must be a separate target-bound rollout with rollback and independent post-activation verification.
