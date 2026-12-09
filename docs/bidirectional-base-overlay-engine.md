# Bidirectional Base-Overlay Engine

## Status
The canonical engine has an offline deterministic planner and a provider-neutral
batch evidence normalizer. It validates consumer policy, classifies change
eligibility, plans base fan-out or overlay promotion, detects overlapping paths
across evidence records, and suppresses duplicate lineage. It does not access
network services or credentials, create branches or pull requests, or mutate
repositories.

## Flow
- Base to overlays: one independent candidate per enabled overlay. Each target
  requires declared capabilities, exclusions, clear conflict state, immutable
  provenance, license disposition, and passed target-specific validation.
- Overlay to base: only explicitly generalizable base_shared, candidate_shared,
  or documentation_only changes can be proposed. overlay_specific changes block.
- Overlay to sibling overlay: direct copying is prohibited. The plan routes
  through reviewed base promotion; a later base fan-out independently evaluates
  the sibling target.

## Evidence normalization and conflict detection
Use `scripts/shared_overlay_evidence.py evidence-batch.json` with a JSON array
of provider-neutral records. Each record carries a stable change ID, origin
overlay, immutable revision, classification, and changed paths. Rename evidence
may include `previous_paths`; both old and new paths participate in conflict
detection.

The normalizer canonicalizes relative POSIX paths, rejects paths escaping the
repository root, deduplicates identical change IDs, and rejects inconsistent
duplicates. It marks both records conflicted when their paths are identical or
one path is an ancestor directory of the other. The conflict flag supplied by
an evidence producer is ignored; the batch result is authoritative for the
paths represented in that batch. Conflict detection is deliberately
conservative and does not claim semantic merge-conflict detection.

## Safety
Stable change IDs and lineage suppress loops. Unknown capabilities, unknown
validation, missing provenance, uncertain licensing, conflicts, and unapproved
security-sensitive changes fail closed. Exclusions match exact paths or
directory prefixes. No force-push, auto-merge, protected-branch writes, or
artifact reuse is possible in the planner or normalizer.

## CLI
```sh
python3 scripts/shared_overlay_engine.py --policy overlays/sync-policy.json \
  --change change-evidence.json --direction base_to_overlay
python3 scripts/shared_overlay_evidence.py evidence-batch.json
```
Directions are base_to_overlay, overlay_to_base, and overlay_to_overlay.
Optional --target-overlay narrows the target; --existing supplies prior IDs.

## Rollout boundary
This remains an offline proposal/evidence layer, not a deployed synchronization
service. Next stages are a GitHub PR adapter with explicit live opt-in,
branch/PR idempotency, target CI polling, and audit records. GitLab must wait
for equivalent adapter tests and authorization review. Consumers should pin an
immutable reviewed engine version, not copy implementations.
