# Requirements Engine (offline contract v1)

The Requirements Engine captures versioned requirement records and validates
identity, provenance, ownership, status, acceptance criteria, dependency and
conflict references, traceability links, and verification evidence.

## Ownership and reuse

- Human-authored issue/specification documents remain canonical where designated.
- GitHub/GitLab Issues remain issue trackers; this engine does not create, edit,
  close, or approve issues.
- Repository Intelligence (#1137) supplies observations and evidence references;
  it is not replaced by a second repository inventory.
- Missing Elements & Dependency Readiness (#1103) and Documentation Intelligence
  (#1128) remain authoritative for their existing findings.
- Contract Template (#1027) owns reusable contract templates.
- Global Authorization Gate (#1011) remains the sole authorization authority;
  Self-Operation (#962) owns lifecycle orchestration.

## Contract

Input is JSON with schema_version 1.0, source provenance, and a requirements
array. IDs are stable and unique. Conflicts are reciprocal and dependencies
must resolve into an acyclic graph. A verified requirement must include a verification method and
evidence references. The engine never infers satisfaction from code presence
or a green workflow.

Run locally:

```sh
python3 -m unittest discover -s tests -p 'test_requirements_engine.py' -v
python3 scripts/requirements_engine.py tests/fixtures/requirements/sample.json
```

Exports are deterministic and include a content digest. The export's execution
policy explicitly disables issue mutations, provider writes, workflow dispatch,
publication, deployment, and mirror propagation. This is a specialist data
contract, not an authorization or lifecycle engine.
