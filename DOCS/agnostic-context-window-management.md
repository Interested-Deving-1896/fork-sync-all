# Agnostic Context Window Management

## Ownership

This capability is a deterministic budget-planning subsystem of the Context Continuity Engine in #1330. It is not a second memory store, context-bundle store, registry, scheduler, dispatcher, or lifecycle journal. Canonical context records and provenance remain owned by #1330.

## Responsibilities

- Consume explicitly declared runtime/model capacity and tokenizer measurements from a capable adapter; this initial implementation accepts numeric measurements supplied by the caller and never infers limits.
- Reserve output capacity and fixed prompt/adapter overhead before calculating usable input capacity.
- Prioritize context slices deterministically, retaining required items such as approvals, denials, safety constraints, exact identities/revisions, unresolved blockers, and provenance.
- Produce a machine-readable allocation and loss report listing every omitted item and reason.
- Report required-item overflow as `over_budget`; never silently discard required items.
- Keep unknown capacity, unsupported tokenizers, and unavailable adapter measurements explicit at integration boundaries.

## Initial implementation

`fsa/context_window_management.py` provides a pure standard-library planner. Lower numeric priority values are preferred; ties are broken by stable item ID. Required items are retained even when they exceed the available input budget. Optional items that do not fit are reported as omitted. No text is tokenized or compressed and no state is persisted.

## Future adapter contract

A future adapter may declare tokenizer identity/version, measurement method, context capacity, output reserve, and adapter limits. Every value must carry provenance and freshness. Missing or untrusted values remain unknown; model names and runtime presence are not capability evidence.

## Verification

Run offline tests with:

```sh
python -m unittest discover -s tests -p 'test_context_window_management.py' -v
```

Tests cover deterministic ordering, required-item preservation, overflow, duplicate IDs, invalid budgets, and loss reporting. This slice does not claim workflow binding, registry registration, model integration, or production operation.
