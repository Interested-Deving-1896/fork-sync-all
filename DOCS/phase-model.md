# FSA Provider-Neutral Phase Model

## Decision and ownership

FSA should use a shared **Phase Model / Phase Contract capability** under the
Self-Operation lifecycle in issue [#962](https://github.com/Interested-Deving-1896/fork-sync-all/issues/962).
This is not a separate scheduler, dispatcher, authorization authority, lifecycle
journal, checkpoint store, or provider adapter.

The Self-Operation Engine owns the top-level lifecycle:
**discover → plan → authorize → execute → verify → reconcile/report**.
The Phase Model describes and validates the ordered, evidence-backed units
inside that lifecycle. Specialist engines retain their domain logic.

Related ownership boundaries:

- **#1011 Global Authorization Gate** remains the sole authorization authority.
  A phase's `authorization_policy_ref` identifies the applicable policy; it
  never grants permission. A running record may cite an external authorization
  decision, but this validator does not interpret or approve it.
- **#1108 Fleet Engine** owns portfolio inventory, identity, ownership, policy,
  and target planning. Phase contracts consume resolved scope; they do not
  recreate fleet discovery or selection.
- **#1126 Checkpoint Engine** owns immutable, versioned, content-addressed
  checkpoints. A phase may reference a checkpoint but cannot create or restore
  one through this contract.
- **#1127 lifecycle contracts** own enrollment, preservation, reconciliation,
  and consolidation semantics. Those workflows may declare phase sequences
  using this shared model.
- **#1049 integration dependency sequencing** remains the owner of integration
  dependency plans. The Phase Model can represent a phase's dependencies but
  does not replace that domain planner.
- Existing provider adapters and dispatch contracts remain the execution
  boundary. A phase definition cannot call providers or dispatch workflows.

## Contract contents

A versioned phase contract identifies:

- stable phase ID, owning engine/issue, scope, and deterministic sequence;
- prerequisite phase IDs and entry/exit conditions;
- required capabilities and an external authorization-policy reference;
- optional binding to an immutable operation-plan SHA-256 digest;
- timeout, bounded retry policy, and serial/parallel concurrency key;
- required evidence, optional checkpoint reference, and recovery guidance;
- whether human review is required.

An execution record binds a phase to a run ID and immutable plan revision. It
records state, attempt, entry/exit condition results, evidence completeness,
and references to external authorization decisions and result/failure evidence.
It is an evidence record, not a durable journal implementation.

## States and transitions

Supported states are:

- `pending`, `blocked`, `running`, `partial`, `suspended`,
  `failed`, `skipped`, and `completed`.

The transition validator rejects unknown or disallowed transitions. Completed
and skipped are terminal. A phase cannot enter running unless entry conditions
are met and an external authorization-decision reference is supplied. This
reference is not evaluated and does not confer authority. Completion requires
met entry and exit conditions, complete evidence, and a result reference.
Retries from failed require an in-budget attempt and an explicit retry-review
reference.

The model deliberately distinguishes:

- phase completion from workflow dispatch acceptance;
- evidence completeness from an optimistic success status;
- capability requirements from authorization;
- retry policy from automatic retry execution;
- checkpoint references from checkpoint creation or restore.

## Safety and non-goals

This implementation is offline and provider-neutral. It performs no network
requests, writes no durable state, starts no timers, schedules no work, dispatches
no workflows, mutates no repositories, merges no PRs, writes no mirrors, and
does not create or restore checkpoints.

Missing prerequisites, incomplete evidence, malformed records, unknown fields,
duplicate JSON keys, and invalid transitions fail closed. A successful schema
validation is not an operational success claim.

## Validation

Run locally:

```bash
python3 -m pip install jsonschema
python3 scripts/validate-phase-model.py
python3 -m unittest discover -s tests -p 'test_phase_model.py' -v
```

The dedicated GitHub Actions workflow runs only on pull requests and pushes,
uses read-only repository permissions, and validates the schema, fixtures, and
focused offline tests. It does not dispatch other workflows or access provider
credentials.
