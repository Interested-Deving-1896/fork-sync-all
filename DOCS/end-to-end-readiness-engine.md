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

## Input and evidence rules

Input is a JSON snapshot conforming to schemas/end-to-end-readiness.schema.json. It must identify exact source revisions, explicit scope, acceptance criteria, source coverage, authoritative requirement owners, dependencies, closure criteria, and evidence references.

A claimed pass without fresh, verified, exact-scope evidence is downgraded to unknown. Not-applicable requires rationale and explicit owner confirmation. Unknown dependencies and cycles fail closed. Missing implementation and missing evidence are distinct states.

## Readiness states

- not_assessed: no mandatory requirements.
- incomplete: mandatory work is missing or partial.
- blocked: mandatory requirements are blocked, failed, or unsupported.
- evidence_incomplete: coverage is incomplete or evidence is stale, inaccessible, unknown, or insufficient.
- implementation_ready: design, implementation, contracts, and tests are proven.
- integration_ready: implementation readiness plus integration, dependencies, and registry are proven.
- execution_ready: integration readiness plus real workflow bindings, authorization enforcement, and provider capability are proven.
- verified_end_to_end: all mandatory requirements pass, including execution and fresh independent verification.
- operationally_sustained: verified end-to-end plus fresh operational observation with an explicit observation window.

No percentage is used; the weakest mandatory prerequisite remains visible.

## Usage

    python scripts/end_to_end_readiness.py --input assessment.json
    python scripts/end_to_end_readiness.py --input assessment.json --format markdown

Exit code 0 means the snapshot was evaluated, not that it passed. Exit code 2 means invalid input.

## Safety and limitations

This implementation is offline and deterministic. It does not collect provider state, inspect credentials, authorize actions, dispatch workflows, execute remediation, update issues, or mutate repositories. Output always states that it is read-only, authorization was not granted, and no execution or writes occurred.

Completeness depends on the supplied source-coverage declaration. The first slice does not independently collect evidence. Registration remains pending under #1168 and workflow binding remains pending under #1175 until their canonical contracts and real entrypoints are verified.
