# Fixture Engine (offline contract v1)

The Fixture Engine validates a versioned manifest of explicitly synthetic test
data, selects fixture dependency closure, calculates canonical SHA-256 content
digests, and generates deterministic seeded metadata variations.

## Reuse and ownership

- Reuse existing rendering fixtures in `config/rendering/fixtures.json`;
  their IDs and evidence classes remain owned by the rendering subsystem.
- Reuse `tests/fixtures/readme-subsystem/` and shared helpers in
  `tests/conftest.py`; do not migrate or duplicate those catalogs wholesale.
- The engine supplies test data; pytest and existing CI remain the test runner.
- #1126 owns production checkpoint records. Fixture checkpoints are synthetic.
- #1137 owns repository observations; fixture observations are not live inventory.
- #1011 remains the sole authorization authority; fixtures cannot authorize.

## Safety and reproducibility

All fixture records must be explicitly synthetic, have provenance, and contain
no credential-like keys. Dependency references must resolve and be acyclic.
Identical manifest content and selection produce identical output digests.
Seeded variation uses a local deterministic PRNG and emits no secrets.

Run locally:

```sh
python3 -m unittest discover -s tests -p 'test_fixture_engine.py' -v
python3 scripts/fixture_engine.py tests/fixtures/fixture-engine/manifest.json --select workflow.failed
```

The engine does not call providers, create repositories, store credentials,
dispatch workflows, publish artifacts, deploy, or propagate mirrors.
