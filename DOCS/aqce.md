# Agnostic Quantum Compute Engine (AQCE)

AQCE is a provider-neutral **planning and integration contract**, not a quantum computer, scheduler, credential broker, or independent authorization authority.

## Ownership

- FSA owns orchestration lifecycle and consumes the canonical engine registry (#1168) and Global Authorization Gate (#1011).
- UAAPI owns the stable API and adapter surface.
- BDFS supplies an optional environment/blended-namespace integration.
- LKF/LKM (the current LKFM building blocks) may report host CPU, GPU and accelerator facts. They do not represent quantum processing units.
- Kernel build projects consume shared host metadata only when it is useful to build or package a host-side simulator/runtime.

## Adapter classes

Keep these categories distinct:

| Class | Examples | Meaning |
|---|---|---|
| Circuit/compiler | OpenQASM 2/3, Qiskit, Cirq, PennyLane, Qibo | Parse, validate, transform or compile circuits |
| Local simulator | Qiskit Aer, qsim, Qulacs, QuEST, PennyLane simulators | Execute locally on CPU/GPU; never claim QPU execution |
| Remote provider | IBM Quantum, Amazon Braket, Azure Quantum, D-Wave | Submit to a provider-managed QPU or annealer; disabled until separately authorized |
| Mock/replay | AQCE built-in mock | Deterministic offline tests; never represented as hardware evidence |

Frameworks and compilers are not automatically execution providers. An adapter must advertise only capabilities proven by conformance tests.

## Offline planner contract

`scripts/aqce-plan.py` reads one JSON request from stdin and emits one deterministic JSON plan. It performs no network access, provider SDK imports, credential lookup, billing operation, circuit execution or host inspection.

Input example:

```json
{
  "schema_version": "1.0",
  "circuit": {"format": "openqasm3", "source": "OPENQASM 3;"},
  "backend": {"id": "aqce.mock", "kind": "mock", "capabilities": ["openqasm3", "shots"]},
  "shots": 100,
  "seed": 7
}
```

The planner validates shape, normalizes metadata, checks requested features against declared capabilities and emits `execution: none`. A remote provider backend is always blocked in this phase. Unsupported or unknown features fail closed; the planner never silently downgrades.

## Safety invariants

- A plan is not authorization, submission, execution or a result.
- No credentials or secret values are accepted in the plan document.
- No automatic provider fallback or retry is allowed.
- Cost estimates are unknown unless a separately verified provider pricing source is supplied; do not invent prices.
- Every future paid submission needs a separately authorized immutable operation plan, idempotency key, cost ceiling, credential reference and exact provider readback.
- Simulator output and mock output must be labeled distinctly from QPU/annealer output.
- Preserve circuit hash, source format, compiler/transpiler versions, backend identity/version, shots, seed, calibration metadata and result provenance when available.

## Upstream discovery candidates

The initial GitHub repository search identifies candidate ecosystems including Qiskit, Cirq, PennyLane, Qibo, Qiskit Aer, Qulacs, QuEST, Amazon Braket SDK and Azure Quantum SDK. These are discovery candidates only. Before implementing an adapter, verify upstream maintenance, SDK/API compatibility, license, provenance, provider terms, authentication and current support. Prefer thin optional adapters; do not vendor third-party code.

## Registry and integration status

AQCE must be registered only through the canonical registry contract being established by #1168. Until that contract is available and reviewed, AQCE is a proposed/pending engine and this offline planner is not evidence of operational integration. BDFS and kernel integrations remain optional and must not create duplicate provider clients or control planes.
