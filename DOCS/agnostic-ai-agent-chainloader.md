# Agnostic AI Agent Chainloader

FSA's provider-neutral coordination capability for agent tool invocation and
agent-to-agent delegation. The first implementation is **offline and plan-only**.

## Implementation

- `scripts/agent-chainloader.py`: validates a proposed task/delegation DAG.
- `schemas/agent-chainloader-plan.schema.json`: version-1 JSON Schema.
- `examples/agent-chainloader/read-only-fanout.json`: bounded read-only fan-out.
- `tests/test_agent_chainloader.py`: deterministic ordering and safety tests.

Run `python3 scripts/agent-chainloader.py examples/agent-chainloader/read-only-fanout.json`
and `pytest -q tests/test_agent_chainloader.py`.

Agents must be explicitly enabled and verified in the supplied registry snapshot.
Tool calls require `tool_call`; delegation requires `delegate`. Child grants are
subsets of parent grants, and child budget units cannot exceed the parent's
declared budget. The first slice accepts read-only tools only. Task count, graph
depth and per-parent fan-out are bounded. Parent and dependency edges are checked
together for cycles. Output is a deterministic topological wave plan; no wave
is executed.

## Authority and trust boundaries

Registry snapshots are inputs, not authorization decisions. This tool does not
authenticate agents, authorize operations, obtain credentials, lease runners,
invoke agents, call FSA tools, persist context, or verify postconditions. Those
responsibilities remain with existing FSA identity, authorization, runner,
context, loop-prevention and evidence owners.

Credential field names and common token/private-key patterns are rejected as
defense in depth, not complete secret scanning. Never place credentials in a
plan. Validation is not authorization, and an agent response is not
independently verified evidence.

## Next qualification stages

1. Bind to the canonical agent/harness capability registry.
2. Add mock-only agent/tool adapters and test cancellation, retries, idempotency,
   partial failures, budget exhaustion and resume.
3. Integrate read-only calls through the existing FSA tool/MCP owner.
4. Verify context handoff and cross-agent fidelity.
5. Qualify identity, operation-scoped authorization, runner isolation and
   evidence before considering mutation-capable adapters.

No live agents or tools are invoked by this implementation.
