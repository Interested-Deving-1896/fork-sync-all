# FSA Self-Build & Self-Operation Pipeline

The versioned contract is `config/self-build-operation-pipeline.json`. It describes the target lifecycle for building, verifying and operating FSA itself.

## Ownership

- Self-Operation (#962) is the top-level lifecycle orchestrator.
- Self-Building (#1143) discovers source candidates and prepares deterministic build plans; specialist build engines perform builds.
- Global Authorization Gate (#1011) is the sole authorization authority.
- Workflow Dispatch Engine (#1136) is the sole workflow dispatch authority.
- Runner Lifecycle & Capacity (#1015) owns runner discovery, health, leases and capacity.

This manifest coordinates those owners; it does not replace them.

## Workflow group versus Full Chain Flush

The pipeline is intended for the **Full Pipeline** functional workflow group. It is explicitly not a member of the existing `full-chain-flush.yml` mirror/README/CI/documentation sequence. The two concepts must not be conflated.

The operator workflow and per-stage workflow bindings remain unregistered until the canonical engine/workflow manifest and dispatch catalog can prove the target workflows and typed inputs. A stage marked `planned` or `blocked` is not operational coverage.

## Stages

1. Bootstrap trust and preflight
2. Discover engines, sources and runtime
3. Build immutable execution plan
4. Validate contracts and authorize
5. Build FSA components
6. Test and independently verify artifacts
7. Stage artifacts and checkpoint evidence
8. Operate approved FSA maintenance tasks
9. Reconcile state and report

## Modes

- `audit`: read-only discovery and evidence inspection.
- `plan`: immutable plan generation and validation; no writes or child workflow dispatch.
- `offline_rehearsal`: fake providers and deterministic fixtures only.
- `isolated_build`: separately authorized isolated build/test; no production repository writes.
- `live_operation`: operation-specific authorization and independent postcondition verification.
- `publish_deploy_mirror`: separate authorization for each publication/deployment/mirror mutation.

## Validation

Run:

```bash
python3 scripts/validate-self-build-operation-pipeline.py
python3 -m pytest -q tests/test_self_build_operation_pipeline.py
```

The validator checks stage IDs, required phases, dependency references and cycles, authority ownership, execution-mode safety, and the requirement for real workflow bindings before a stage can be marked registered or verified.

## Current implementation status

This PR adds a declarative target contract and offline validator/tests only. It does not claim the self-build lifecycle is implemented. The current stage bindings are intentionally null and statuses planned/blocked where actual execution dependencies are not yet evidenced. No workflows are dispatched by validation.

The next integration step is to extend the canonical domain-engine manifest (#1168) with these engine/stage relationships and register real workflow bindings through #1175/#1136. Only then should an operator entrypoint be exposed in the Full Pipeline group.
