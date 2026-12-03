# Association Engine

Issue: [#1316](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1316)

## Current implementation slice

The initial implementation is a deterministic, offline validator for supplied
entity/association snapshots. It checks stable entity IDs, supported relationship
types and lifecycle states, dangling endpoints, duplicate edges, missing
provenance, inferred-state warnings, and cycles in `depends_on` relationships.

## Trust and ownership

- This is a consumer/validation slice, not a new entity registry or graph database.
- It does not discover repositories, issues, PRs, commits, workflows, engines,
  capabilities, requirements, tests, artifacts, milestones, or provider objects.
- `inferred` never becomes `verified`; this evaluator never grants verification
  or selects an authoritative source.
- Dependency-cycle checks apply only to `depends_on`; other relation types are
  not assumed acyclic.
- Missing provenance is a warning; dangling references and malformed records
  are errors.
- No provider API, credentials, network access, mutation, dispatch, merge, or
  deployment is used.

## Input shape

A JSON document contains `entities` (each with an `id`) and `associations`
(each with `source_id`, `relation`, `target_id`, `state`, and optional
`provenance`). Supported relationship types and states are explicit in
`scripts/association_engine.py`.

## Run

```sh
python3 scripts/association_engine.py association-snapshot.json --output report.json
pytest -q tests/test_association_engine.py
```

A valid structural report is not proof that a relationship is true. Consumers
must retain source revision, provenance, freshness, and verification evidence
from their owning systems. Registry registration remains with #1168.
