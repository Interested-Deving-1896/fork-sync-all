# Agnostic What Remains Before True End-to-End Operation Engine

Stable ID: end-to-end-readiness  
Tracking issue: #1545  
Implementation slice: offline and read-only

## Purpose and ownership

This evaluator explains what remains before one explicitly scoped FSA capability or workstream can be called end-to-end operational. It does not replace the lifecycle or specialist engines.

- #962 owns discover → plan → authorize → execute → verify → reconcile/report and final self-operation acceptance.
- #1319 owns next-step recommendations; #1314 owns narrative claim calibration.
- #1168 owns canonical engine registration; #1175 owns workflow bindings and Full Pipeline membership.
- #1011 remains the sole authorization authority.
- #1237/#1248 own evidence and completion semantics; #1059 owns preflight/postflight; #1240 owns mutation plans/execution.

## Input contract and evidence rules

Input is a JSON snapshot conforming to `schemas/end-to-end-readiness.schema.json`. It identifies one exact scope, source revisions, evaluation time, acceptance criteria, coverage, authoritative requirement owners, dependencies, severity, impact, closure criteria, next verification source, and evidence references.

A claimed pass requires at least one evidence item that is verified, exact-scope, source-attested fresh, pinned to one of the declared source revisions, and observed no later than the assessment timestamp. A pass without qualifying evidence becomes `unknown`. Evidence freshness is source-attested in this offline slice; the evaluator does not independently collect provider state or infer that an attestation is true.

A `not_applicable` result requires an owner rationale and explicit owner confirmation. Unknown dependencies and cycles fail closed. Missing implementation and missing evidence remain distinct states. Contradictory coverage (complete while uninspected sources remain) is rejected.

## Output and reproducibility

The report preserves all assessed requirements, including verified progress, and emits mandatory gaps with:
- stable gap and requirement IDs, state, severity, impact, and rationale;
- authoritative owner and dependency IDs;
- closure criteria and the next authoritative verification source;
- evidence references and a freshness classification.

The report includes source revisions, collection coverage, limitations, per-dimension readiness, and a deterministic SHA-256 digest over the canonical report content (excluding the digest field itself). Markdown and JSON output are deterministic for identical input snapshots.

## Readiness states

- `not_assessed`: no mandatory requirements.
- `incomplete`: mandatory work is missing or partial.
- `blocked`: mandatory requirements are blocked, failed, or unsupported.
- `evidence_incomplete`: coverage is incomplete or evidence is stale, inaccessible, unknown, or insufficient.
- `implementation_ready`: design, implementation, contracts, and tests are proven.
- `integration_ready`: implementation readiness plus integration, dependencies, and registry are proven.
- `execution_ready`: integration readiness plus real workflow bindings, authorization enforcement, and provider capability are proven.
- `verified_end_to_end`: all mandatory requirements pass, including execution and fresh independent verification.
- `operationally_sustained`: verified end-to-end plus fresh operational observation with an explicit observation window.

No percentage is used; the weakest mandatory prerequisite remains visible. A readiness label is an assessment result, not an authorization grant or an assertion that this evaluator itself has performed execution.

## Example assessment

A revision-pinned, read-only example for the current workflow-dispatch exposure workstream is provided at `examples/end-to-end-readiness/workflow-dispatch-exposure.json`. It deliberately reports known registry, workflow-binding and final-writer blockers, preserves the PR-event test evidence as a narrower completed dimension, and marks uninspected provider/operational sources as incomplete. It is an illustrative snapshot, not live provider telemetry.

## Usage

    python scripts/end_to_end_readiness.py --input assessment.json
    python scripts/end_to_end_readiness.py --input assessment.json --format markdown

Exit code 0 means the snapshot was evaluated, not that it passed. Exit code 2 means invalid input.

## Safety and limitations

This implementation is offline and deterministic. It does not collect provider state, inspect credentials, authorize actions, dispatch workflows, execute remediation, update issues, or mutate repositories. Output always states that it is read-only, authorization was not granted, and no execution or writes occurred.

Completeness depends on the supplied source-coverage declaration. The evaluator does not independently prove that the source list is exhaustive. Registration remains pending under #1168 and workflow binding remains pending under #1175 until their canonical contracts and real entrypoints are verified.
