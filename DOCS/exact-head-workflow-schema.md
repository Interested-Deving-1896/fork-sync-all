# Exact-Head and Workflow-Schema capabilities

This document describes the initial offline evaluation layer for issue #1283.

## Exact-Head evaluator

Run:

```sh
python3 scripts/exact_head.py path/to/captured-exact-head-evidence.json
```

The input identifies an expected full commit SHA, an optional expected base SHA, a required-check set, and captured provider observations. Each observation includes a check name, full head SHA, optional base SHA, status/conclusion, run identity/attempt, observation time, and source reference.

The evaluator emits one result per required check and an overall state:

- `verified_exact_head` only when pagination is declared complete and every required check has a matching exact head/base and a successful completed conclusion.
- `failed` for failed, skipped, wrong-head, wrong-base, or conflicting required evidence.
- `inconclusive` for missing, in-progress, unsupported, incomplete, or otherwise insufficient evidence.

The evaluator is offline and read-only. It does not collect check runs, prove that a provider adapter paginated correctly, dispatch/rerun/cancel workflows, or authorize a merge. The declared required-check set and supplied observations must come from trusted upstream policy and provider adapters. Do not treat a caller-supplied `pagination_complete` flag as independently verified evidence.

## Workflow-Schema evidence normalizer

Run:

```sh
python3 scripts/workflow_schema_report.py path/to/captured-workflow-validator-evidence.json
```

The normalizer combines captured results from existing validator layers:

- `yaml_syntax` — YAML parsing.
- `upstream_schema` — authoritative GitHub Actions workflow JSON schema validation (currently GAVI in Validate Config).
- `local_policy` — repository-specific workflow guards and policy checks.
- `reusable_contract` — reusable-workflow caller/callee interface validation.
- `provider_acceptance` — explicit provider-side acceptance evidence, when available.

Every validator result identifies its ID and version. The report is pinned to a full repository revision and includes files, schema references, findings, and source references. Overall validity requires complete coverage and valid results for all supplied validators. A provider acceptance result is reported separately; local schema validity does not imply provider acceptance or successful workflow execution.

This first slice normalizes captured validator evidence. It does **not** parse YAML or execute GAVI/other validators itself. Existing validators remain authoritative and must not be replaced by this normalizer.

## Architecture and lifecycle

Stable candidate IDs:

- `verification.exact-head`
- `validation.workflow-schema`

These are implementation candidates, not yet registered operational engines. The canonical registry remains #1168 and real workflow bindings remain #1175. This PR does not create a registry, provider collector, dispatcher, scheduler, event bus, authorization gate, parallel schema source, or new workflow.

Next steps before operational status:

1. Add provider adapters that supply complete, revision-pinned observations and independently establish pagination/coverage.
2. Bind the Exact-Head evaluator into PR Gate/PR lifecycle consumers only after the expected SHA, required-check policy, and adapter evidence are all explicit.
3. Compose GAVI and existing YAML/guard/shell validators into a single revision-pinned Workflow-Schema invocation in Validate Config, retaining each validator's separate outcome.
4. Validate reusable-workflow input/output/permission contracts and provider-specific acceptance semantics.
5. Register engine/capability ownership in #1168 and actual invocations/postconditions in #1175.
6. Add provider-backed integration tests; offline fixtures alone do not establish live provider behavior.

Neither capability performs repository or provider mutations. They do not merge, publish, dispatch, cancel, rerun, update refs, alter settings, or propagate mirrors.
