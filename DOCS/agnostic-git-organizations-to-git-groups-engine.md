# Agnostic Git Organizations to Git Groups Engine (#1492)

## Purpose

Assess explicitly mapped GitHub Organizations against GitLab top-level Groups. The engine uses the shared v1 contract in `schemas/org-group-mapping.schema.json` and the common offline evaluator in `scripts/org_group_mapping_contract.py`.

## Input and execution

The input is a revision-pinned mapping document containing explicit immutable provider IDs and normalized observations for both providers. The CLI accepts only a local JSON file:

```sh
python3 scripts/agnostic_git_organizations_to_git_groups.py --input tests/fixtures/org-group-mapping-valid.json
```

The engine does not perform provider requests. It reports incomplete inventories, missing identities, retired mappings, unavailable resources, subgroup misuse, and mutable metadata drift. It never adopts a destination based on matching names or paths.

## Ownership and safety

#1149 owns transport and provider capability discovery; #962 owns lifecycle composition; #1011 remains the sole authorization authority; #1168 owns canonical registration; #1175 owns workflow bindings; #1126/#1410 own normalized observations and tracking. This PR does not add any of those authorities or claim operational registration.

No group creation, deletion, rename, transfer, membership/permission synchronization, project/repository migration, workflow dispatch, activation, or mirror propagation is implemented. Output is an offline read-only assessment only.
