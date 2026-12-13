# Agnostic Important Next Stage Engine

The **Agnostic Important Next Stage Engine** selects and explains the most important valid next lifecycle stage for an operation, workflow, repository, or delivery plan.

It is a provider-neutral decision-support capability, not an executor. It evaluates a declared stage graph, current statuses, dependency completion, evidence references, priority, risk, and review requirements. It recommends at most one next stage, with a deterministic priority and tie-break policy, and lists stages blocked by missing dependencies or evidence.

## Safety and authority

- Missing or malformed operation/stage data, duplicate IDs, unknown dependencies, and dependency cycles fail closed.
- Only pending stages with all dependencies completed and required evidence references present are eligible.
- Skipped, blocked, or in-progress stages are never treated as completed.
- High/critical risk or explicit review requirements add a human-review hand-off.
- Every execution hand-off requires a fresh operation- and stage-bound FSA Global Authorization Gate #1011 decision.
- A supplied allow decision is merely observed as input; this engine never grants authorization.
- The engine never executes a stage, accesses credentials, calls providers, dispatches workflows, changes trust, merges, deploys, or propagates mirrors.

## Input

A JSON object contains an `operation_id` and a non-empty `stages` array. Each stage has `id`, `title`, `status`, integer `priority` (0–100), `depends_on`, `risk`, and, by default, non-empty `evidence_refs`. Set `evidence_required` to false only when the stage contract genuinely has no evidence prerequisite.

## Selection

Eligible pending stages are ordered by priority descending, then original input order, then stage ID. The first is recommended. If none qualify, the engine reports that no actionable next stage is currently available. It does not invent missing work or infer successful completion.

## Run

```sh
python3 -m unittest discover -s tests -p 'test_important_next_stage_engine.py' -v
python3 scripts/important-next-stage-engine.py input.json
```

The initial implementation is offline and advisory-only. Integrations with workflow planners, verification engines, or provider adapters must preserve this authority boundary and provide their own authenticated evidence.
