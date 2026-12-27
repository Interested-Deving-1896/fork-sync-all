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

## Workflow-binding qualification (draft contract extension)

A workflow binding is a many-to-many relationship between an engine and a real workflow entrypoint. Optional metadata on non-operational candidates may describe a repository, workflow file, invocation type, role, functional group, Full Pipeline membership, and supported management actions. Existing partial and missing bindings remain valid without those fields.

An engine may be marked operational only when at least one operational binding identifies its namespace/project, workflow file, actual invocation type and invocation, role, non-empty management action set, and independent postcondition verification. The management list declares supported controls; it does not grant permission to perform them. In particular, `execute`, `cancel`, and `retry` remain subject to their owning policy and #1011 authorization. `full_pipeline` is explicit membership and is never inferred from workflow group membership or dispatchability.

This extension is a proposal on a draft branch stacked on PR #1250. It does not make the manifest canonical, promote any candidate, dispatch workflows, or grant execution authority.


## Pending progress and trust candidates

Draft PR #1578 supplies offline read-model implementations for three proposed capabilities. The stacked candidate-registry proposal keeps all three engine and capability records explicitly `pending`:

- `agnostic-next-meaningful-milestone` / `agnostic-progress.next-meaningful-milestone`: deterministic recommendation over explicitly authorized planning candidates, verified-satisfied dependencies and blocker-free inputs. A ranking is not execution permission.
- `agnostic-objective-completion` / `agnostic-progress.objective-completion`: completion requires explicit required criteria, verified acceptance, independent postcondition verification and evidence references. Workflow success, issue closure, percentages or agent claims alone are insufficient.
- `agnostic-live-trust-evidence` / `agnostic-trust.live-evidence-envelope-validation`: validates captured envelope structure, digest shape and freshness offline. It does not collect live evidence, authenticate issuers, verify signatures/trust roots, check revocation, prevent replay, perform remote read-back or grant authorization.

These records are provisional proposals only. They claim no operational workflow binding, operator controls, Full Pipeline membership, live trust collection or authorization capability. #1168 remains the canonical registry owner; #1175 remains the workflow-binding and Full Pipeline membership owner; #1011 remains the sole authorization authority. Do not promote lifecycle state based on the presence of implementation files or generic PR CI.
