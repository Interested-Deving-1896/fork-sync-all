# Git Organization ↔ Git Group Mapping Contract

## Scope

This versioned, provider-neutral contract binds a GitHub Organization to a GitLab **top-level Group**. It is shared by FSA #1492 (GitHub Organization → GitLab Group) and #1493 (GitLab Group → GitHub Organization). It is a data contract and offline evaluator, not a second provider registry, scheduler, credential store, authorization service, or canonical engine registry.

GitHub organization numeric IDs and GraphQL node IDs, plus GitLab numeric group IDs, are identity anchors. Both the GitHub numeric ID and node ID must match the pinned mapping and the observation; a mismatch is blocked. GitHub logins, GitLab paths, names, and display metadata are mutable attributes. A path/login change therefore produces metadata drift, not a new identity or an implicit remapping.

## Resource boundaries

- A GitLab subgroup has a non-null parent group ID and is not eligible for an organization mapping.
- GitHub Teams are member groupings inside an Organization; they are not GitLab namespace Groups.
- Repositories/projects, project boards, members, invitations, access grants, and permissions are outside this contract.
- A visible/shared GitLab project is not evidence that a group owns it.
- `config/gitlab-subgroups.yml` and its OOC counterpart remain unchanged and retain their existing repository-placement meaning.

## Mapping record

Each mapping has a stable mapping ID, lifecycle status (`proposed`, `active`, `retired`), explicit authority (`github`, `gitlab`, `joint`), immutable provider identities, and provenance. The optional loop-prevention fields carry an originating operation ID and last reconciled mapping revision; duplicate operation IDs are rejected.

Exactly one mapping may reference a given GitHub organization identity per GitHub instance, and exactly one may reference a GitLab group identity per GitLab instance. No name/path matching, implicit adoption, or inferred mapping is allowed.

## Observation and completeness

Inputs contain a revision-pinned mapping set and two normalized provider observations. Each observation declares its provider instance and pagination/access completeness, and each individual resource carries an explicit `accessible` boolean. An inaccessible mapped resource is reported as `resource_inaccessible`, distinct from an absent identity or incomplete inventory. Any incomplete inventory or explicit incomplete reason blocks the assessment.

The observation includes a freshness policy with timezone-aware ISO-8601 `evaluation_time` and non-negative `max_age_seconds`. The evaluator computes observation age deterministically; future-dated or over-age evidence blocks assessment as incomplete. Provenance timestamps and observation timestamps must be timezone-aware ISO-8601. This policy is supplied by the caller; it is not a live provider freshness guarantee.

## Directional assessment

Both directional engines use the same mapping and observation contract. Direction changes which side is labelled source and target; it does not change identity semantics. Results distinguish matched-but-unverified snapshots, mutable metadata drift, identity mismatches, missing identities, inaccessible resources, unavailable/archived resources, wrong resource type, retired mappings, and incomplete/stale evidence. Caller-supplied offline snapshots cannot authenticate provider state, so no match is reported as verified.

The evaluator is deterministic and read-only. A successful identity/metadata comparison is `matched_unverified`, not `verified`; external authenticated observation and freshness checks remain future integration requirements. Every result has `action: none`; the report states zero provider requests and mutations. It does not create, rename, move, delete, adopt, or synchronize anything.

## Ownership and integration

- #1149 owns provider transport, host identity, and capability discovery; no HTTP or credential adapter is introduced here.
- #962 owns the discover → plan → authorize → execute → verify → reconcile/report lifecycle.
- #1011 remains the sole authorization authority.
- #1168 owns canonical engine/capability registration; this work does not guess or modify the canonical manifest path.
- #1175 owns workflow-to-engine bindings; no operational binding or Full Pipeline membership is claimed.
- #1126/#1410 own normalized observations, longitudinal tracking, and checkpoints where applicable.
- #1490/#1491 remain separate Project ↔ Groups/Subgroups work.

## Validation

```sh
python3 scripts/org_group_mapping_contract.py --input tests/fixtures/org-group-mapping-valid.json --direction github_to_gitlab
python3 scripts/org_group_mapping_contract.py --input tests/fixtures/org-group-mapping-valid.json --direction gitlab_to_github
python3 -m pytest tests/test_org_group_mapping_contract.py -q
```

This fixture is synthetic. No live provider collection or mutation is performed.
