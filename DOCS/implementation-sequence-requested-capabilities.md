# Implementation Sequence and Requested Capabilities evaluators

This is an initial offline, read-only implementation slice for issue #1324. It consumes snapshots exported by existing FSA owners; it does not create a registry, request database, dependency graph, work queue, scheduler, dispatcher, authorization gate, blocker store, evidence store, or lifecycle journal.

## Implementation Sequence Engine

Run:

\`\`\`sh
python3 scripts/implementation_sequence.py path/to/sequence-snapshot.json
\`\`\`

Input schema version 1 contains:
- \`source_revisions\`: exact source IDs and revisions used to construct the snapshot;
- \`stale_sources\`: source IDs known to be stale (any non-empty list makes the plan inconclusive);
- \`items\`: stable IDs, accountable owners, explicit lifecycle states, prerequisite IDs, and optional rationale/source references.

The evaluator emits deterministic topological waves, preserving independent work as parallel candidates. Missing prerequisites, cycles, unfinished prerequisites outside the candidate set, invalid lifecycle values, and missing owners fail closed. It does not infer authorization or execution from a plan. \`execution_authorized\` and \`dispatched\` are always false.

A prerequisite is treated as satisfied only when its supplied lifecycle is one of implemented, registered, integrated, activated, or verified. This is a planning rule, not a claim that all those states are interchangeable; the original state is retained in the output.

## Requested Capabilities & Engines Engine

Run:

\`\`\`sh
python3 scripts/requested_capabilities.py path/to/request-registry-snapshot.json
\`\`\`

Input schema version 1 contains original request records and a read-only snapshot of canonical registry entries. Each request preserves its original wording and source reference and names an explicit target ID. Matching is exact and provider-neutral; no fuzzy matching or intent rewriting is performed.

Coverage values:
- \`available\`: exact registry entry lifecycle is operational;
- \`partial\`: exact entry lifecycle is partial;
- \`not_yet_available\`: exact entry is planned or blocked;
- \`deprecated\`: exact entry is deprecated;
- \`missing\`: no exact entry exists;
- \`unverified\`: an exact entry exists but has an unknown lifecycle.

The output deliberately sets independent implementation and workflow-binding verification flags to false. A registry lifecycle is not proof of implementation, binding, activation, or execution. Non-engine deliverables (integration, adapter, workflow, test, documentation) are preserved as request kinds but are not falsely looked up as engine/capability entries.

## Ownership and integration gates

- #1168 owns the only canonical engine/capability registry.
- #1029 owns the dependency graph; #1049 owns integration/activation readiness.
- #1153 owns durable workstreams and blockers; #1237 owns operation/proof semantics.
- #1208 owns recorded system and regression evidence.
- #1011 remains the sole authorization authority; #1136 dispatches; #1175 owns workflow bindings.
- The versioned registry contract is proposed in PR #1250. This implementation uses its engine/capability distinction but does not duplicate its schema or validator.

These CLIs accept snapshots; provider collectors/exporters, authoritative request-source adapters, typed #1237 evidence binding, canonical #1168 registration, and #1175 operational workflow bindings remain separate integration work. Until those are completed and independently verified, both engines are offline evaluators, not operationally registered engines.

No live provider reads/writes, dispatch, merge, deployment, credential/settings change, or mirror propagation is performed.
