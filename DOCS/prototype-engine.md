# Prototype Engine (offline contract v1)

The Prototype Engine validates and exports reviewable architecture/prototype
proposals. It records pinned inputs, assumptions, unknowns, unresolved decisions,
alternatives and rationale, component boundaries, contracts, threat model, data
flows, failure modes, acceptance criteria, fixture needs, and migration notes.

## Fidelity and promotion

Supported fidelity levels are conceptual, schema/API contract, pseudocode, and
offline integration fixture. This initial implementation emits inert proposal
artifacts only. A local proof-of-concept runner is intentionally not included:
it requires a separately reviewed sandbox boundary, disposable filesystem,
resource limits, and explicit network/credential denial.

Promotion is always human-reviewed. A passing validator does not authorize
implementation, execution, repository writes, workflow dispatch, publication,
deployment, or mirror propagation.

## Reuse and ownership

- Requirements Engine (#1157) supplies normalized requirement identities and
  acceptance criteria.
- Fixture Engine (#1158) supplies deterministic test data.
- Repository Intelligence (#1137) supplies read-only repository evidence.
- Contract Template (#1027) owns reusable contract templates.
- Self-Building (#1143) owns build-plan integration.
- Self-Operation (#962) owns lifecycle; Global Authorization Gate (#1011) is
  the sole authorization authority.

Run locally:

```sh
python3 -m unittest discover -s tests -p 'test_prototype_engine.py' -v
python3 scripts/prototype_engine.py tests/fixtures/prototype-engine/proposal.json
```
