# Agnostic Engine(s) Runner Engine

## Purpose

The Agnostic Engine(s) Runner is FSA's provider-neutral execution adapter for
registered local engines. It gives individual engines a consistent invocation
contract and coordinated workflows a common way to obtain execution plans and
structured results.

It complements GitHub Actions, GitLab CI, runner-status, forge-capacity
governance, and workflow orchestration. Those systems provide scheduling and
platform capacity; this engine standardizes how an FSA engine is described,
planned, invoked, timed, and reported.

## Initial contract

- Registry: config/agnostic-engines-runner.yml declares engine identities,
  entrypoints, argument vectors, enablement, and timeouts.
- Schema: schema/agnostic-engines-runner.schema.json defines the interchange contract.
- Planner: the plan command emits a deterministic JSON plan without invoking the engine.
- Local executor: run invokes a repository-local entrypoint using an argument
  vector, never a shell string, and passes input as a temporary JSON file.
- Result envelope: reports engine identity, mode, completion time, exit status,
  stdout, and stderr.
- Regression tests cover registry matching, planning, execution opt-in, input
  handling, and path containment.

## Usage

Discover registered engines (including disabled entries):

    python3 scripts/agnostic-engines-runner.py list
    python3 scripts/agnostic-engines-runner.py inspect --engine example-engine

The registry is empty until engines are explicitly registered. Discovery does
not execute engines; inspect reports the declared contract for one ID.

Plan (default):

    python3 scripts/agnostic-engines-runner.py plan --engine example-engine

Execution requires execution_enabled: true in the registry and explicit opt-in:

    python3 scripts/agnostic-engines-runner.py run --engine example-engine --input request.json --allow-execution

Example registration:

    engines:
      - id: example-engine
        name: Example local engine
        enabled: true
        execution_enabled: false
        entrypoint: scripts/example-engine.py
        argv: ["python3", "{entrypoint}", "--input", "{input_file}"]
        timeout_seconds: 120

## Boundaries in this phase

- No remote workflow dispatch, provider API calls, credential handling, or provider mutations.
- No automatic activation; the registry starts empty and existing workflows are not migrated.
- No shell interpolation or shell execution.
- Execution is local to the checked-out repository and has a bounded timeout.
- Platform scheduling, queue admission, and runner allocation remain with existing adapters and the capacity governor.

## Next integration stages

1. Add adapters for supported local execution environments.
2. Connect read-only capacity observations to admission decisions.
3. Add GitHub Actions and GitLab CI invocation adapters after independent review
   and provider-specific test coverage.
4. Migrate engines incrementally, retaining existing workflows until parity is demonstrated.
