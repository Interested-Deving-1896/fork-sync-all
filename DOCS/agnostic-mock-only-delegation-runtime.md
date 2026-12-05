# Agnostic Mock-only Delegation Runtime Engine

The runtime is a deterministic, fixture-driven execution layer for testing the
FSA agent-delegation contract. It is intentionally mock-only and composes the
Agnostic AI Agent Chainloader validator and its in-memory mock adapters.

## Run

```bash
python3 scripts/mock-delegation-runtime.py \
  examples/agent-chainloader/read-only-fanout.json \
  examples/mock-delegation-runtime/fixtures.json
pytest -q tests/test_mock_delegation_runtime.py
```

The first argument is a Chainloader plan. The second is a version-1 fixture
document validated by `schemas/mock-delegation-runtime-fixtures.schema.json`.
Fixtures define scripted agent outcomes, tool return values, bounded retries,
and optional cancellation-at-start. Output contains stable ordered task events,
results, and recorded mock calls.

## Contract and limits

- Deterministic in-memory mock agents and tools only.
- Uses the Chainloader plan validator before any adapter call.
- Preserves parent/dependency blocking and the harness retry cap (1–3).
- Emits `side_effects: false`, `authorization_performed: false`, and
  `production_adapters_loaded: false`.
- No provider SDKs, network, credentials, shell commands, workflow dispatch,
  runner integration, persistence, or production endpoints.
- A mock result is not evidence of authorization and does not enable a
  production agent or tool.

Production integration remains owned by the canonical FSA identity,
authorization, runner, registry, workflow-binding, evidence, and MCP systems.
