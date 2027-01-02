# Agnostic Runner Chainloader Engine (ARCE)

## Purpose

ARCE plans a bounded sequence or dependency graph of execution stages and identifies runner profiles whose supplied qualification evidence satisfies each stage. It coordinates the description and verification contract for hand-offs; it is not itself a runner, provider adapter, queue, capacity manager, workflow dispatcher, general scheduler, credential broker, or authorization authority.

A chain is bound to one immutable operation ID and source repository/commit/tree. Each stage declares dependencies, required capabilities, minimum qualification, workload class, bounded timeout/attempt count, and retry-safety/idempotency metadata.

## Ownership and overlap audit

| Existing owner | ARCE relationship |
|---|---|
| #905 runner/provider adapters | Consume normalized capability contracts; do not reimplement provider APIs. |
| #1015 Runner Lifecycle & Capacity | Consume health/capacity/lease/cleanup outcomes; #1015 owns those lifecycles. |
| #1581 Agnostic Environment Engine | Consume environment identity, compatibility, and capability evidence. |
| #1923 ALREVEE | Consume local runtime/isolation/cleanup qualification; a container is not disposable-VM qualification. |
| #1136 Workflow Dispatch | Dispatch remains outside ARCE and separately authorized. |
| #1386 AI Agent Chainloader | Agent/tool delegation is distinct from runner-stage placement and artifact hand-off. |
| #1011 Global Authorization Gate | Sole authority. ARCE reports authorization as not_evaluated; each action-bearing stage needs its own operation-bound decision. |
| #1168 / #1175 | Canonical engine registration and workflow binding remain separate acceptance decisions. |

The repository already contains workflow DAGs and child-workflow hand-off patterns (including Full Chain Flush rehearsal). Those are workflow-specific orchestration, not a provider-neutral runner-chain contract. ARCE must consume their authoritative boundaries rather than wrap or duplicate their dispatch and capacity behavior.

## Initial implementation status

The initial component is deliberately offline and deterministic:

- schemas/runner-chain-plan.schema.json defines the versioned input envelope.
- scripts/agnostic_runner_chainloader.py validates inputs, rejects cycles and unsafe retry declarations, evaluates supplied runner-profile evidence against stage requirements, and emits a stable placement plan and digest.
- tests/fixtures/agnostic-runner-chainloader/plan.json contains synthetic profiles only.
- tests/test_agnostic_runner_chainloader.py covers deterministic ordering, qualification mismatch, stale evidence, cycles, duplicate IDs, secret-bearing fields, retry safety, and authorization non-inference.

Run locally:

    python -m unittest tests.test_agnostic_runner_chainloader
    python scripts/agnostic_runner_chainloader.py tests/fixtures/agnostic-runner-chainloader/plan.json

No provider lookup is performed. Runner profile claims are input data and are not independently authenticated by this planner. A candidate profile is not a lease or reservation and is not permission to launch a workload.

## Qualification model

The planner recognizes increasing levels: declared_only, observed, smoke_tested, isolated_workload_qualified, disposable_vm_qualified.

Eligibility additionally requires verified evidence status, healthy runner state, explicit contaminated=false, evidence timestamps covering the supplied evaluation time, all required capabilities, and workload-class compatibility. Missing, stale, contradictory, unknown, or insufficient evidence fails closed.

## Security and lifecycle invariants

- Source, artifacts, logs, runner output, and prior-stage results remain untrusted until verified by an accepted verifier.
- Only declared, content-addressed artifacts may cross a future hand-off boundary. Ambient workspaces, host sockets, implicit environment, and credentials are excluded.
- Parent approval is not inherited by child stages, retries, resume, target changes, or runner substitutions. #1011 must authorize each action-bearing stage at the actual writer/execution boundary.
- Retry count is bounded to three. More than one attempt requires explicit retry safety and an idempotency key; this declaration is not proof of idempotency.
- A selected profile is only a deterministic candidate, not an assignment, lease, or dispatch.
- No chain is complete until required postconditions and cleanup are independently verified by their owning authorities.

## Current limitations / next work

This first slice does not implement live adapters, leases, capacity reservations, runner invocation, workflow dispatch, artifact transfer, checkpoint/resume, cancellation, retry execution, or cleanup. It does not authenticate supplied evidence and does not evaluate #1011 authorization. The JSON Schema describes structural constraints; semantic checks are enforced by the Python validator and tests.

Next steps:
1. Obtain authoritative input/output contracts from #905, #1015, #1581, #1923 and #1136; reconcile them with this provisional input envelope.
2. Add artifact manifests/attestations, checkpoint integrity, chain-state transitions, and cancellation/reconciliation schemas.
3. Add fake-only runner adapters and mock hand-off tests asserting zero provider calls and zero runner launches.
4. Add adversarial verification for provenance forgery, artifact tampering, replay, privilege escalation, concurrent chains, and cleanup failures.
5. Request independent security review and exact-head CI evidence.
6. Only then propose #1168 registration and #1175 workflow binding.

## Execution boundary

This implementation is plan-only. It has no network client, provider writer, subprocess launch, workflow-dispatch path, credential access, runner registration, infrastructure provisioning, or mutation executor. It must remain offline/mock-only until separately authorized under #1011 and independently reviewed. No merge, release, deployment, mirror propagation, or production activation is authorized by this work.
