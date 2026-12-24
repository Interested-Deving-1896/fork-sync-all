# Domain-engine and reusable-capability contract

This document defines the validation contract for the single canonical domain-engine manifest owned by issue #1168. It does **not** create a second registry and does not claim that a complete inventory has been audited or registered.

## Two distinct record types

- **Engine** — an operational owner with a stable identity, lifecycle, implementation entrypoint, safety class and (when operational) a real workflow binding.
- **Capability** — a versioned reusable interface that one or more engines implement and one or more engines consume. A capability may be an in-process library or contract and does not automatically need its own workflow or execution lifecycle.

The relationship is many-to-many. `engine.provides` and `engine.consumes` reference capability IDs; `capability.implementation_engines` and `capability.consumer_engines` reference engine IDs. These references must resolve within the same manifest. Engines may also declare typed `dependencies` (`engine` or `capability`) with an optional rationale, plus a unique `supported_interfaces` list. Dependency references must resolve to the declared record kind; self-dependencies and duplicate typed dependencies are rejected.

## Required shared metadata

Every entry declares:

- stable lowercase `id`;
- `kind` (`engine` or `capability`);
- accountable `owner`;
- `lifecycle` (`pending`, `planned`, `partial`, `operational`, `blocked`, `deprecated`);
- `contract_version`;
- `safety_class` (`read_only`, `planned_mutation`, `mutation`, `protected_mutation`).

An engine marked `operational` must identify an implementation entrypoint and at least one operational workflow binding. That binding must state the workflow file, actual invocation, and postcondition verification. A workflow file's existence or generic dispatchability is not sufficient.

A capability declares non-empty input, output and error contracts plus side-effect semantics (`none`, `read_only`, or `declared`). It may be reused by multiple engines without creating another dispatcher, registry, scheduler, authorization gate or workflow.

## Semantic interpretation and consistency

The proposed `semantic.interpretation-consistency` capability should accept already validated observations and evidence references. Its outputs should preserve separate findings for consistency, contradictions, ambiguities and unknowns. Rules must be versioned and deterministic for a given input/rule version.

It complements rather than replaces:

- API-response validation (transport, HTTP, parsing and schema validity);
- the Classifier Engine (#1222), which assigns evidence-supported labels;
- domain policy owners such as BDFS, KPort and provider adapters.

It must not invent facts or taxonomies, silently resolve conflicts, promote unknown evidence, authorize mutations, or claim that an operation executed. Semantic consistency is not proof of runtime support or end-to-end completion.

## Promotion rules

A declaration remains planned/partial/blocked until its implementation, deterministic fixtures, safety boundary, evidence output and actual invocation path are verified. Registration is not enablement, authorization, dispatch or proof of execution.

`config/fleet-engine.json` remains the repository/source inventory; it is not a substitute for this manifest. Workflow bindings belong to the existing #1175 contract, dispatch to #1136, and authorization to #1011.

## Validation

Run:

```sh
python3 scripts/validate-domain-engine-manifest.py path/to/domain-engine-manifest.json
python3 -m pytest -q tests/test_domain_engine_manifest.py
```

The proposed canonical manifest path in this PR is `config/domain-engine-manifest.json`. It currently contains seventeen provisional records: eight engine candidates and nine reusable capabilities. The three evidence-engine candidates from #1312, #1313 and #1314 are explicitly pending and read-only; their implementation entrypoints are proposed in companion draft PR #1375, not on main. Each has an explicitly missing operational workflow binding, so none is claimed operational. This is a deliberately incomplete sample, **not** a complete engine inventory or evidence that any candidate is operational. 

The provisional Appwrite candidate adds one pending engine and two pending read-only capabilities. Its implementation is proposed separately in draft PR #1370; the registry candidate does not claim that code is present on this branch or on `main`. The shared Validate Config binding is validation-only, and the operational Appwrite lifecycle binding is explicitly missing. Appwrite Reviews remains outside the registry because #1391 has not established a documented external request/result interface or stable machine-readable result contract.

The `pending` lifecycle is reserved for candidates awaiting implementation, binding, and evidence review; the one `partial` capability record describes only the evidenced partial contract. The canonical path becomes authoritative only when this contract is accepted into `main`; the full inventory and ownership audit remain pending under #1168.


## Naming and abbreviation aliases (provisional #1606 extension)

The candidate manifest supports aliases as metadata on an existing canonical engine/capability record and on a typed workflow binding. This is an extension of #1168's single manifest, not a second naming database.

Each alias preserves its original display spelling and declares:
- `value`: human-readable alias (2–64 characters);
- `status`: `proposed`, `active` or `deprecated`;
- `provenance`: why the alias exists and who proposed/approved it;
- optional `introduced_at`, `replaced_by` and `deprecated_at` metadata to preserve alias history.

Alias lookup case-folds and collapses whitespace without rewriting the stored spelling. Canonical IDs remain the only dependency/reference keys. Active aliases resolve to one canonical owner; deprecated aliases continue to resolve to their original owner with a warning; proposed aliases are visible but never resolve as active names. All aliases, including proposed and deprecated ones, participate in global collision detection against other aliases and canonical IDs.

Workflow-binding aliases resolve to the owning engine plus the exact workflow file. Actions/operations, pipeline stages and API/interface names must be attached to a canonical owner already represented by the accepted #1168 record model; the naming engine must not create a parallel entity registry or invent owners.

The offline implementation is `scripts/fsa_naming_abbreviation.py`:
```sh
python3 scripts/fsa_naming_abbreviation.py config/domain-engine-manifest.json --resolve ARPE
python3 scripts/fsa_naming_abbreviation.py config/domain-engine-manifest.json --glossary
python3 scripts/fsa_naming_abbreviation.py config/domain-engine-manifest.json --suggest
```

The suggestion command derives deterministic initials from canonical engine `display_name` values (falling back to stable IDs), capability IDs and workflow filenames. It reports collisions against canonical IDs, existing aliases and other suggestions. Every result is proposed-only and marked `never_automatic`; a human owner must review and explicitly add an alias to the canonical manifest before it can resolve.

The engine and capability are provisional candidates in draft PR #1250 and issue #1606. `FSA-NAE` and `KPE` are recorded only as proposed aliases; they are not active. `ARPE` is an active alias for the pending canonical ARPE engine candidate. No alias is automatically assigned, no canonical ID is changed, and no live service or workflow binding is claimed until #1168 and #1175 accept their respective contracts.


## Structural schema and semantic validator boundary

The Draft 2020-12 JSON Schema and the deterministic Python validator enforce the same structural record boundary. Engine and capability records reject undeclared top-level properties. Nested implementation, workflow-binding, dependency and capability-contract objects are typed and closed to unknown properties. Optional implementation scope, workflow-binding reason/role, and explanatory notes are explicit string fields rather than untyped extension points. The schema validates local shapes, required fields, value types, enumerations and the operational-engine entrypoint/binding shape.

The Python validator additionally enforces manifest-wide semantics that are not expressed by the schema: unique canonical IDs, typed reference resolution, dependency self-reference and duplicate checks, global case/whitespace-normalized alias collision detection, deprecated-alias replacement rules, and lifecycle-dependent operational-binding semantics. These checks are not replaced by schema validation. Tests exercise both validators against the canonical candidate manifest and representative malformed nested records; a candidate is accepted only when both layers accept it.
