# FSA Implementation Slice Engine

**Status:** initial plan-only implementation; proposed capability, not registered as operational.

The Implementation Slice Engine decomposes an approved objective into bounded work units. It preserves the original objective and constraints, then validates that each proposed slice has scope, non-goals, an owner, dependencies, outputs, acceptance criteria, tests and evidence requirements.

## Ownership

- This engine decomposes work; FSA #1324 sequences slices.
- FSA #1029 remains the canonical dependency/stack graph.
- FSA #1237/#1208 remain the evidence and operation-record owners.
- FSA #1248 remains the feature/blocker/partial-contract lifecycle read model.
- FSA #1168 remains the sole engine registry.
- FSA #1011 remains the sole authorization authority.

## Initial interface

```sh
python3 scripts/implementation-slice.py objective-slices.json
```

The input format is defined in `schema/implementation-slice.schema.json`. The CLI validates the supplied decomposition and emits deterministic JSON with stable slice IDs and a digest of the normalized slice set. Namespaced `extensions` objects are preserved at the input, objective, slice and owner levels; unknown top-level fields remain rejected so extension data is explicit rather than silently accepted.

This first implementation validates caller-supplied slice proposals; it does **not** use an LLM to invent or rewrite work items. This keeps semantic decomposition reviewable and avoids treating model output as trusted instructions.

## Safety

The output is always `plan_only`. Execution, scheduling and dispatch are disabled. The tool performs no network access, credential lookup, repository mutation or workflow dispatch. It rejects raw credential fields, unknown dependencies, self-dependencies and dependency cycles.

A slice is marked `proposed`, not started, implemented, integrated or verified. The output's `contract_validated` flag means only that the slice record passed this input validator; it does not mean the slice is implementation-ready. A passing schema/test does not register the engine or prove downstream workflow integration.

## Fixture-only end-to-end composition

The CLI also accepts `--fixture-evidence fixture.json`. This mode composes a plan with explicit synthetic handoff fixtures for the #1029 dependency graph and #1324 sequence owner, then evaluates criterion-level evidence records. The fixture must bind to the exact plan digest and immutable objective source revision; sequence order must respect the proposed dependencies; evidence must uniquely cover declared acceptance criteria.

The report uses only `fixture_verified`, `fixture_disproven`, or `fixture_inconclusive` and labels itself `fixture_only`. Missing evidence remains inconclusive; failed evidence is disproven. A fixture report is not an authoritative graph/sequence read, a #1237 conclusive proof record, or evidence of real implementation, integration, activation, or operational support. No upstream APIs or writes are performed.

## Remaining integration

- Consume authenticated canonical request/workstream records instead of copied inputs.
- Export dependency references to #1029 and hand the DAG to #1324.
- Link implementation PRs, CI runs and evidence through #1208/#1237/#1248.
- Register in #1168 only after the real CLI/API entrypoint, integration tests and exact-revision evidence satisfy its registration contract.
