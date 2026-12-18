# Agnostic Merge-Containment Engine v1

**Status:** offline implementation proposal; unregistered, inactive, read-only.  
**Stable ID:** `agnostic-merge-containment`  
**Authority:** #1011 authorizes this bounded offline implementation; #1168 remains the only registry authority and #1175 the only workflow-binding authority.

## Purpose and boundaries

This engine inventories and assesses routes that can merge PRs/MRs or advance refs. It is an assurance component, not an executor, merge authority, dispatcher, scheduler, provider registry, or authorization gate. It has no network client, token interface, secret reader, or provider-write adapter.

The implementation accepts evidence snapshots from an independently authorized read-only collector. It cannot establish that a snapshot is authentic merely because it is syntactically valid. Evidence provenance, collection identity, provider read-back, and freshness remain responsibilities of the upstream evidence contracts.

## Route taxonomy

The classifier keeps these operations distinct: `pr_merge`, `native_auto_merge`, `merge_queue`, `pr_branch_update`, `rebase`, `direct_ref_update`, `force_ref_update`, `mirror_or_import`, `tag_mutation`, `release_mutation`, `dispatch_orchestration`, and `unknown`.

A dispatch/orchestration route is not itself a merge. It is recorded as a potential caller/capability path and must be linked to the downstream writer. A fork/upstream sync or mirror is not silently reclassified as a PR merge. Tag and release changes remain separate because they can move the effective source without a PR merge.

## Assessment rules

A route is considered contained only when the supplied evidence explicitly establishes a blocked, inert, read-only, or proposal-only state **and** writer inventory, alternate-path accounting, effective permissions, credential class, immutable full source revision (40- or 64-character hexadecimal Git object ID), timezone-qualified observation timestamp, a required evidence-expiry timestamp later than the observation, and a `verified` evidence state are present. `observed` evidence is not sufficient for a contained disposition. Enabled mutation routes are exposed. Missing, malformed, unknown, stale, incomplete, contradictory, or unsupported evidence is unknown and fails closed. Observation timestamps later than the assessment time are explicitly unknown; future-dated evidence cannot establish containment. The aggregate report also rejects non-boolean coverage claims and empty inventories as partial.

Aggregate assurance is partial when coverage is incomplete or any route is unknown. Exposed routes prevent a contained result. The engine must not make repository-wide claims from a partial inventory.

## Determinism and plans

Assessment and plan identifiers are SHA-256 digests of canonical JSON. The planner emits descriptive recommendations and target context only. Every plan is explicitly non-executable, non-authorizing, and non-mutating. It does not contain shell commands, provider API payloads, workflow dispatch inputs, or credential references beyond opaque classification labels.

## Ownership and integration

- #1011: operation-scoped authorization; no authority is delegated to this engine.
- #1168: sole registry and registration acceptance; this implementation is not registered.
- #1175: sole workflow binding authority; no binding is proposed as active.
- #1240: future mutation lifecycle/execution coordination, if separately authorized.
- #1237/#1248: evidence provenance/freshness/completion.
- #1136: workflow catalog/dispatch and run correlation.
- #1549: event normalization and provenance; this engine consumes evidence, it does not dispatch events.
- #1526: separate remediation candidate; no acceptance or merge is implied.

## Running offline tests

From the repository root:

```sh
python -m unittest discover -s tests -p 'test_merge_containment*.py' -v
```

The fixtures are synthetic and intentionally include an exposed GitHub native-auto-merge capability, an incomplete GitLab mirror writer, and normalized workflow-AST structures. They are test data, not live provider observations. The offline CI also parses every `.github/workflows/*.yml` and `.yaml` file with Ruby's standard YAML parser, verifies that each has a jobs mapping, and asserts that six known privileged PR/merge/rebase entrypoints remain structurally detectable. This does not yet construct a complete transitive call graph through reusable workflows, composite actions, shell functions, and provider API adapters.

## Limitations and next steps

This first implementation does not recursively parse the complete FSA workflow/script/API call graph, resolve GitHub/GitLab effective permissions or native settings, collect live provider evidence, validate JSON Schema instances with an external validator, or perform full YAML AST analysis. Those are explicitly outstanding; no whole-repository containment assertion is made. The GitHub/GitLab fixture model and structural/adversarial unit tests establish the initial contract and fail-closed logic, not full route coverage.

Registration, activation, provider adapters, workflow bindings, and any write path require their own authority/acceptance. Automatic merging remains disabled.
