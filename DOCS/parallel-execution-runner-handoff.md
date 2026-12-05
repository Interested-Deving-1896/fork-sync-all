# FSA parallel execution and runner handoff planner

This is the first offline implementation slice for FSA #1380. It extends the
existing runner-capacity and admission foundation in #1163; it does not create
a second runner manager, queue, scheduler service, dispatcher or authorization
authority.

## Contract

Input is JSON matching `schema/parallel-execution-plan.schema.json`.
Tasks form a directed acyclic dependency graph. Runner pools are revisioned
observations supplied by the existing Runner Manager and declare profile,
capabilities, trust level and currently available slots. The planner emits
deterministic dependency waves bounded by `max_parallelism`, with a declared
pool/profile placement for each task.

A runner handoff is accepted only when the target task explicitly depends on
the source task and the handoff names an artifact reference plus SHA-256 digest.
The plan never transfers credentials or live processes. Chainload is a
continuation plan, not process migration or a trust-boundary upgrade.

## Run

```sh
python3 scripts/parallel-execution-plan.py --input plan.json
```

The output always states `plan_only: true`, `dispatch_enabled: false`, and
`runner_allocation_enabled: false`. Revalidate live pool capacity, evidence
freshness, FSA #1011 authorization, #1136 dispatch policy and #1248 evidence
before a separately authorized execution path is enabled.

## Validation

```sh
python3 -m unittest tests/test_parallel_execution_plan.py
```

Coverage includes deterministic bounded scheduling, dependency barriers,
cycles, missing capacity, capability/trust matching, duplicate identities,
and digest-bound artifact handoffs. This planner does not contact GitHub,
GitLab, runners or any external service.
