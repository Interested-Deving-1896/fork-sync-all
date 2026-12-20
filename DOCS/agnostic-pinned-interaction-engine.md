# Agnostic Pinned Interaction Engine

The Agnostic Pinned Interaction Engine (APIE) plans downstream work caused by a pinned-element event. It is an offline, deterministic coordinator; it does not resolve pins, approve them, enforce them at build/deploy boundaries, or execute consumer actions.

## Ownership and integration

- FSA #1384 owns canonical pin identity, resolution, provenance, approval and enforcement semantics.
- FSA #1268 owns README/documentation inventory, drafting and validation.
- FSA #1026 owns source-code ↔ README mapping and impact/drift semantics.
- The existing README subsystem and marker parser/writer remain authoritative. PR #1040's marker audit is an existing read-only preflight; APIE does not replace it.
- FSA #1168 remains the sole engine registry; #1175 remains the workflow-binding authority. APIE is not registered until #1168 defines the canonical manifest path/schema.
- FSA #1011 is the sole authorization authority. A pin, event, approval reference, or generated plan never grants permission.

## Event and plan

schema/agnostic-pinned-interaction.schema.json defines version-1 event, consumer-catalog and plan shapes. Events carry a stable event ID, event type, idempotency key, operation identity and a pin reference with immutable source identity and evidence digest. Consumer declarations name an existing engine, interaction type, subscribed event types, dependencies and whether that capability is supported.

fsa/agnostic_pinned_interaction_engine.py and scripts/agnostic-pinned-interaction-engine.py validate inputs, detect duplicate/replayed event IDs and idempotency keys, check dependency graphs for unknown edges and cycles, enforce a bounded fan-out, block out-of-order causation, classify impact, order consumers deterministically, and emit a plan digest. Unsupported, stale, revoked and untrusted states are explicit. Revoked/untrusted or stale pins cannot schedule compatibility requalification; only audit, provenance, documentation-impact and security-review interactions remain eligible as defined in code.

The plan always declares execution_mode=offline_plan_only, authorization_granted=false, and side_effects=[]. Targets are proposals for existing owners; they are not dispatched.

## Example interactions

A verified pin may produce a documentation audit, README mapping impact report, and consumer compatibility requalification plan. A revoked pin may produce documentation/provenance/security review while compatibility requalification is blocked. A proposed pin is not approval and does not authorize a write. Replayed event IDs or idempotency keys produce duplicate-replay outcomes.

## Non-goals and safety

No provider API, network request, workflow dispatch, notification delivery, README/docs write, source edit, pin mutation, lockfile rewrite, Git ref update, BDFS storage write, mirror propagation, release, deployment, merge, or settings/credential change is performed. Repository content and event metadata are untrusted data, never executable instructions.

## Validation

~~~bash
python3 -m unittest discover -s tests -p 'test_agnostic_pinned_interaction_engine.py' -v
python3 -m json.tool schema/agnostic-pinned-interaction.schema.json >/dev/null
python3 scripts/agnostic-pinned-interaction-engine.py --event event.json --consumers consumers.json
~~~

The current implementation is a deterministic planning foundation only. It does not claim live event ingestion, consumer workflow bindings, pin-store integration, engine registration, or production enforcement.
