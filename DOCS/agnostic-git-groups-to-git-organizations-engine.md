# Agnostic Git Groups to Git Organizations Engine (#1493)

## Purpose

Assess explicitly mapped GitLab top-level Groups against GitHub Organizations. This is the reverse direction of #1492 and consumes the same v1 mapping contract and evaluator; it does not define a second mapping format or registry.

## Input and execution

The input is a revision-pinned mapping document with immutable GitLab numeric group IDs and GitHub organization IDs/node IDs. The CLI accepts only a local JSON file:

```sh
python3 scripts/agnostic_git_groups_to_git_organizations.py --input tests/fixtures/org-group-mapping-valid.json
```

GitLab subgroups (non-null parent ID) are rejected as organization targets. Full paths and logins are mutable metadata only. Shared/visible projects, GitHub Teams, and membership/access relationships are not promoted into organization identities.

## Ownership and safety

#1149 owns transport and provider capability discovery; #962 owns lifecycle composition; #1011 remains the sole authorization authority; #1168 owns canonical registration; #1175 owns workflow bindings; #1126/#1410 own normalized observations and tracking. No parallel registry, scheduler, credential layer, or authorization evaluator is introduced.

No organization creation, deletion, rename, transfer, membership/permission synchronization, project migration, workflow dispatch, activation, or mirror propagation is implemented. Output is an offline read-only assessment only.
