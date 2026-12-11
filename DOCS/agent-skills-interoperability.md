# Agent Skills interoperability contract

## Purpose

FSA already provides provider-neutral skill discovery, inspection, validation, and export through `scripts/agent-skills.py`, `config/agent-skills.yml`, and the `/api/fsa/skills` routes. This document defines the next interoperability layer: connecting portable skill packages to agent capability profiles and FSA-owned engine/workflow capabilities without introducing parallel registries or execution authorities.

The JSON Schema in `schemas/agent-skills-interoperability.schema.json` is the versioned contract for normalized descriptors, agent profiles, compatibility reports, and invocation plans.

## Core model

- **Skill package:** portable instructions/resources with a stable package digest. A package is descriptive input, not trusted executable code.
- **Agent profile:** evidence-backed statement of what a particular adapter/runtime can consume. Model identity or runtime presence alone is not capability evidence.
- **Engine capability:** a capability owned and registered through the canonical engine manifest (#1168). Until that contract is accepted, references remain proposed/pending and no manifest path is inferred.
- **Workflow binding:** a real invocation/management relationship owned by #1175. A skill reference is not a workflow binding.
- **Compatibility report:** deterministic comparison of one exact skill digest with one observed agent profile revision.
- **Invocation plan:** a read-only, pinned description of a possible operation. It is never a dispatch request or authorization grant.

## Lifecycle distinctions

Keep these states separate:

`discovered → inspected → validated → compatibility-evaluated → plan-generated`

Operational stages are owned elsewhere and are not implied by this sequence:

`authorized → dispatched → started → completed → independently-verified`

The first sequence is safe for offline/read-only operation. The second requires the owning authorities and independent evidence. Missing or stale data remains `unknown`, not success.

## Trust and execution boundary

1. Discovery, validation, export preview, compatibility evaluation, and plan generation must not execute skill instructions, bundled scripts, shell commands, tools, or workflows.
2. A future invocation adapter must submit a typed request to the owning engine/workflow interface. It must never interpret arbitrary skill text as executable commands.
3. Workflow dispatch remains with #1136; engine/workflow bindings remain with #1175.
4. Authorization remains exclusively with #1011. A compatibility result or invocation plan cannot approve an operation.
5. Operation identity, evidence, and proof remain with #1237; lifecycle tracking remains with #962.
6. No implicit fallback to another provider, engine, workflow, or target is permitted when a declared capability is unavailable.
7. Descriptors must carry exact skill digests and source provenance. Never treat a mutable path or display name as immutable identity.

## Compatibility evaluation

A compatibility evaluator should compare:
- package format and schema version;
- required versus supported capabilities;
- declared input/output types;
- required resources and dependencies;
- adapter/runtime limits;
- provider-specific transformations and their lossiness;
- evidence freshness and source revision.

Results are `compatible`, `compatible_with_warnings`, `unsupported`, `blocked`, or `unknown`. Every nontrivial result includes reasons and evidence references. Unsupported or unobserved capabilities must not be inferred from a model name, tags, installed runtime, or the presence of a skill file.

## Invocation-plan requirements

An invocation plan pins the skill digest, target identity/revision, capability and engine references, verified workflow-binding reference, input schema, expected outputs, operation identity, safety class, required authorization, budget class, and postconditions.

The schema deliberately requires:
- `mode: plan_only`;
- `dispatch.owner: FSA-Workflow-Dispatch`;
- `dispatch.state: not_dispatched`;
- an explicit authorization decision that defaults to `not_requested` or `pending`.

These are guardrails for planning artifacts, not substitutes for the owning systems' enforcement. No API route that dispatches an operation is introduced by this contract.

## Canonical ownership

| Concern | Canonical owner |
|---|---|
| Skill package discovery and provider path configuration | Existing Agent Skills foundation |
| Domain-engine/capability registry | #1168 |
| Engine-to-workflow binding | #1175 |
| Workflow dispatch | #1136 |
| Global authorization | #1011 |
| Operation identity, evidence, proof | #1237 |
| Lifecycle | #962 |
| Request traceability and sequencing | #1324 |

Do not create a second engine registry, agent directory, tool catalogue, dispatcher, scheduler, authorization gate, evidence store, or lifecycle journal.

## Delivery status

This contract is a design/implementation foundation only. It does not claim that all providers support the same skill semantics, that every FSA engine is registered, that every engine has a workflow binding, or that any skill can currently be invoked end-to-end. Integration with #1168 and #1175 remains pending their accepted canonical contracts and verified bindings.

## Offline interoperability engine

The contract is now backed by a reusable, side-effect-free Python module:
`scripts/agent_skills_interoperability.py`.

- `package_digest(record)` computes a deterministic SHA-256 over the sorted relative file inventory and file bytes, rejecting inventory paths that escape the package.
- `normalize_skill_record(...)` converts a validated discovery record into a versioned descriptor with provenance and a pinned digest. Capabilities are taken only from explicit `metadata.capabilities` declarations and begin in `pending` state; they are never guessed or treated as registered.
- `evaluate_compatibility(...)` compares explicit format, schema, capability, lossiness, and evidence-freshness declarations. Missing evidence remains `unknown`; unsupported declarations remain `unsupported`.
- `build_plan(...)` creates a `plan_only` artifact only when the capability reference is canonically `resolved`, and always sets authorization to `not_requested` and dispatch to `not_dispatched`.

These functions do not execute instructions, scripts, tools, workflows, or provider operations. They are currently an offline library surface; a CLI/API projection and canonical #1168/#1175 integration remain separate follow-on work.


## Interoperability CLI and read-only API projection

The interoperability layer also exposes a CLI projection and a toggle-gated
read-only API endpoint:

```bash
python3 scripts/agent-skills-interoperability.py list \
  --provider all --observed-at 2026-12-11T12:00:00Z

python3 scripts/agent-skills-interoperability.py evaluate \
  --descriptor descriptor.json --profile agent-profile.json \
  --evaluated-at 2026-12-11T12:01:00Z
```

The CLI reuses the existing discovery and validation command, emits
digest-pinned descriptors, and evaluates only explicitly supplied agent
profiles. Missing capability evidence remains `unknown`. The HTTP projection
is `GET /api/fsa/skills/interoperability?provider=all`; it inherits the existing
`skills` feature toggle and performs discovery/normalization only. It does not
write files, execute skill content, invoke an agent, create an invocation plan,
or dispatch a workflow. Its timestamp records observation time, not proof of
agent capability or canonical engine registration.
