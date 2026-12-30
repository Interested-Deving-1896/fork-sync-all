# Agnostic Cross-Project Planning and Contract-Conformance Work Engine

**Engine ID:** `agnostic-cross-project-planning`  
**Input contract:** `agnostic-cross-project-plan/v1`  
**Result contract:** `agnostic-cross-project-plan-result/v1`

## Purpose

Coordinate a deterministic work plan across explicitly named projects and versioned contracts. The engine makes dependencies, conformance evidence, gaps and next actions visible in one plan. It is an FSA planning/control-plane component, not a second authorization authority or an autonomous repository agent.

## Responsibilities

- Validate project identities, repository references, required contract IDs and dependency edges.
- Validate a versioned contract inventory and project-to-contract evidence references.
- Order projects deterministically by dependency using a topological sort; reject missing dependencies and cycles.
- Distinguish verified conformance from partial, missing, failed, stale, blocked and unknown evidence.
- Bind a verified claim to the exact contract version, project, source revision, declared scope and timestamp.
- Produce a deterministic, machine-readable work plan with outstanding checks and suggested next work.
- Preserve known gaps instead of treating absent evidence as success.

## Explicit non-responsibilities

- No project discovery, GitHub/GitLab API calls, repository cloning or file edits.
- No issue/PR creation, workflow dispatch, scheduler, provider writes, merge, release, deployment or mirror propagation.
- No credential inspection, authorization decisions or permission changes.
- No claim that a source revision or evidence is authentic merely because the input says so. Evidence provenance and signature verification remain owned by the applicable evidence-verification contracts.
- No replacement for FSA #1011 (authorization), #1168 (canonical engine/capability registry), #1175 (workflow bindings), or the relevant contract owners.

## Input and use

Provide a JSON snapshot conforming to `schemas/agnostic-cross-project-plan-v1.schema.json`. Example:

```json
{
  "schema": "agnostic-cross-project-plan/v1",
  "mode": "read-only",
  "execution_authorized": false,
  "assessed_at": "2026-12-12T20:00:00Z",
  "projects": [
    {"id":"fsa","repository":"Interested-Deving-1896/fork-sync-all","depends_on":[],"required_contracts":["planning-v1"]},
    {"id":"bdfs","repository":"Interested-Deving-1896/btrfs-dwarfs-framework","depends_on":["fsa"],"required_contracts":["planning-v1"]}
  ],
  "contracts": [{"id":"planning-v1","version":"1.0.0"}],
  "evidence": []
}
```

Run locally:

```sh
python3 scripts/agnostic_cross_project_planning.py snapshot.json
python3 scripts/agnostic_cross_project_planning.py snapshot.json --output plan.json
pytest -q tests/test_agnostic_cross_project_planning.py
```

Missing evidence is reported as outstanding work. A `verified` status is accepted only when it is complete, version-matched and not later than the assessment timestamp. This is structural validation, not independent evidence authentication.

## Integration stages

1. **Current:** offline planner, strict input contract, deterministic dependency ordering and regression tests.
2. **Next:** consume signed/source-attested evidence envelopes from the existing verifier interfaces; retain exact source revision and collection coverage.
3. **Later:** register the engine and capability with the canonical #1168 contract and bind an explicitly approved workflow through #1175.
4. **Separately gated:** any write-capable executor must obtain fresh #1011 authorization and revalidate it at the final writer boundary. Planning output never grants permission.

## Safety invariant

Every result has `mode=read-only`, `execution_authorized=false`, `provider_access=false`, `repository_mutations=false`, `workflow_dispatch=false` and `merge_or_mirror=false`. These are output invariants, not configurable flags.
