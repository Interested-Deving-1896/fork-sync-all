# Agnostic Engine Gate Governance Engine

## Purpose

The Agnostic Engine Gate Governance Engine defines, validates, binds, and audits the gate requirements associated with each registered FSA engine. It makes gate coverage explicit and evidence-based; it does not make authorization decisions or execute operations.

This capability is a profile and evidence validator, not a second global gate, engine registry, workflow registry, dispatcher, scheduler, credential broker, or writer.

## Authority and ownership

| Concern | Authority | Governance engine responsibility |
|---|---|---|
| Global and scoped authorization | #1011 | Consume the declared policy boundary; never decide or grant authorization |
| Canonical engine identity and registration | #1168 | Validate supplied engine identity against revision-pinned registry evidence; do not invent a registry path/schema |
| Engine-to-workflow bindings | #1175 | Validate supplied workflow-binding evidence; do not create a competing workflow registry |
| Enforcement assessment and independent verification | #1326 | Require evidence of enforcement coverage and independent verification |
| Writer discovery, final-boundary checks, bypass coverage | #1352 | Require evidence for each declared writer-boundary obligation |
| PR code-quality checks | PR Gate | Treat as code-review/CI evidence only, never as runtime authorization |

A gate profile describes what an engine must satisfy. It cannot authorize the engine, override global deferrals, or replace a final authorization check at the actual writer/provider boundary.

## Gate profile contract

The JSON Schema at schema/engine-gate-profile.schema.json defines one standalone profile document. It is deliberately not a registry manifest. Canonical engine registration remains exclusively owned by #1168, whose manifest path and schema must be obtained from its accepted contract rather than guessed here.

A profile declares stable identifiers and ownership, risk and safety classes, capabilities and mutation classes, required approvals and evidence obligations, provider capabilities, credential classes (never secret values), workflow bindings, execution and verification boundaries, dependencies, and recovery behavior.

Profiles for read-only or plan-only engines cannot declare live mutation classes. Incompatible safety/execution declarations are rejected.

## Evidence evaluation

The validator consumes a profile and a separate evidence document. Evidence is bound to the exact normalized profile SHA-256 fingerprint, engine/profile identifiers, an explicit source revision and observation timestamp, and each required evidence item with a status and matching source revision.

Missing, stale, unsupported, contradictory, malformed, or unverified evidence blocks the profile. Duplicate records are contradictory; unknown requirement IDs are unsupported. The evaluator does not infer successful coverage from an absent record, a green PR, a workflow name, or an engine registration.

The CLI is read-only:

    python3 scripts/agnostic_engine_gate_governance.py --profile profile.json
    python3 scripts/agnostic_engine_gate_governance.py --profile profile.json --evidence evidence.json

A successful profile evaluation means only that the supplied profile is structurally valid and its required evidence records satisfy this validator's declared checks. It is not an authorization decision, production readiness approval, or proof that a provider writer enforces the gate.

## Lifecycle

1. Resolve engine identity from the canonical #1168 registry at an exact revision.
2. Obtain required workflow bindings from #1175.
3. Load the applicable gate profile and validate its contract.
4. Gather revision-pinned evidence from owning authorities (#1011, #1326, #1352, and other declared owners).
5. Evaluate completeness, identity, fingerprint, freshness, and consistency.
6. Report satisfied or blocked status with deterministic blockers.
7. For any requested operation, the caller must separately obtain applicable #1011 authorization and the actual writer must re-check it immediately before mutation.
8. Independently verify postconditions under the owning execution and assurance contracts.

## Safety invariants

- Default-deny remains the responsibility of #1011.
- Profiles cannot grant permissions or widen an authorization.
- No mutation, dispatch, credential access, or provider write is performed by this engine.
- Exact source revisions and profile fingerprints are mandatory for evidence.
- Unknown, incomplete, stale, contradictory, or unsupported evidence fails closed.
- Final writer-boundary enforcement remains mandatory even when a profile is satisfied.
- No production enforcement activation is implied.

## Current implementation boundary

This implementation provides a standalone profile validator, evidence evaluator, JSON Schema, CLI, and focused tests. It does not register this engine in #1168, because the canonical registry contract is not yet established. It does not claim workflow integration or operational status. Registration and workflow binding remain pending until their owning contracts and exact-revision evidence are available.
