# Bidirectional Base-Overlay Engine

## Status
The initial canonical engine is an offline, deterministic proposal planner. It
validates consumer policy, classifies change eligibility, plans base fan-out or
overlay promotion, and suppresses duplicate lineage. It does not access network
services or credentials, create branches or pull requests, or mutate repositories.

## Flow
- Base to overlays: one independent candidate per enabled overlay. Each target
  requires declared capabilities, exclusions, clear conflict state, immutable
  provenance, license disposition, and passed target-specific validation.
- Overlay to base: only explicitly generalizable base_shared, candidate_shared,
  or documentation_only changes can be proposed. overlay_specific changes block.
- Overlay to sibling overlay: direct copying is prohibited. The plan routes
  through reviewed base promotion; a later base fan-out independently evaluates
  the sibling target.

## Safety
Stable change IDs and lineage suppress loops. Unknown capabilities, unknown
validation, missing provenance, uncertain licensing, conflicts, and unapproved
security-sensitive changes fail closed. Exclusions match exact paths or
directory prefixes. No force-push, auto-merge, protected-branch writes, or
artifact reuse is possible in this planner.

## CLI
```sh
python3 scripts/shared_overlay_engine.py --policy overlays/sync-policy.json \
  --change change-evidence.json --direction base_to_overlay
```
Directions are base_to_overlay, overlay_to_base, and overlay_to_overlay.
Optional --target-overlay narrows the target; --existing supplies prior IDs.

## Rollout boundary
This is the first executable slice, not the deployed synchronization service.
Next stages are provider-neutral evidence collection and a GitHub PR adapter
with explicit live opt-in, branch/PR idempotency, target CI polling, and audit
records. GitLab must wait for equivalent adapter tests and authorization review.
Consumers should pin an immutable reviewed engine version, not copy implementations.
