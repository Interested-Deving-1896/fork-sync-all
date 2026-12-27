# Agnostic AI Agent Chainloader

FSA's provider-neutral coordination capability for agent tool invocation and
agent-to-agent delegation.

## Current implementation slices

- `scripts/agent-chainloader.py`: offline validator for a proposed task/delegation DAG.
- `scripts/agent-chainloader-mock.py`: deterministic mock-only contract harness.
- `schemas/agent-chainloader-plan.schema.json`: version-1 JSON Schema.
- `examples/agent-chainloader/read-only-fanout.json`: bounded read-only fan-out.
- `tests/test_agent_chainloader.py`: validator regression tests.
- `tests/test_agent_chainloader_mock.py`: adapter contract, ordering, failure,
  timeout retry, cancellation, and no-side-effect tests.

Run:

```bash
python3 scripts/agent-chainloader.py examples/agent-chainloader/read-only-fanout.json
pytest -q tests/test_agent_chainloader.py tests/test_agent_chainloader_mock.py
```

## Adapter contract and safety boundary

The mock harness accepts only exact `MockAgentAdapter` and
`MockToolAdapter` instances. It runs only in-memory fixtures, in dependency
order, and reports `side_effects: false`. It models completed, failed, timeout,
and cancelled agent outcomes; retries are capped at three. A failed parent or
dependency blocks downstream work. Tool fixtures are recorded but never reach
a real tool endpoint.

This is **not** a production executor. It does not import provider SDKs, open
network connections, read credentials, invoke shell commands, dispatch
workflows, or authenticate/authorize operations. The type check is an explicit
test boundary, not a substitute for production authorization.

## Existing FSA ownership

Production integration must use canonical owners rather than duplicate their
authority: identity and credential controls, #1011 authorization, #1015 runner,
#1035 loop prevention, #1168 engine registry, #1171 agent/harness capability
registry, #1175 workflow bindings, #1237/#1248 evidence, and #1257 MCP
integration. Registry snapshots supplied to the validator remain evidence
inputs, not authorization decisions.

No production agent or tool is invoked by these changes. Mutation-capable tools
remain out of scope until operation-scoped authorization, isolated execution,
evidence verification, and end-to-end qualification are complete.
