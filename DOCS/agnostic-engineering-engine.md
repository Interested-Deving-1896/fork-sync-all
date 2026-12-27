# Agnostic Engineering Engine

## Status and intent

This is the architecture and contract proposal for an **Agnostic Engineering Engine** (AEE). It defines a provider-neutral engineering lifecycle that can coordinate work across FSA-managed repositories and connected engineering systems. This milestone is documentation and contract design; it does not claim an executable planner, agent orchestrator, or automatic implementation workflow is already deployed.

## Purpose

AEE converts an approved engineering objective and its current disposition into a traceable, bounded, reviewable engineering process. It answers:

- What outcome is requested, and how will success be measured?
- What systems, repositories, interfaces, and dependencies are in scope?
- What work packages and sequencing are required?
- Which checks, evidence, reviewers, and approvals are mandatory?
- What was actually changed, tested, reviewed, deferred, or blocked?

The engine should be agnostic to forge, language, build system, operating system, package manager, AI agent, and execution environment wherever practical. Agnostic means a common contract with explicit provider-specific adapters—not pretending that all providers and toolchains behave identically.

## Lifecycle

AEE models work as an explicit state machine:

1. **Intake** — capture the objective, requester, scope, constraints, expected outcome, and requested authority.
2. **Disposition** — obtain a fresh ACDE assessment for affected resources and operations. Missing or stale disposition triggers investigation or defer.
3. **Discovery** — inspect repository structure, ownership, architecture, dependencies, existing issues/PRs, tests, and current implementation.
4. **Engineering plan** — define work packages, dependencies, risk, acceptance criteria, rollback/recovery, and validation matrix.
5. **Authorization check** — evaluate each proposed action against #1011 and any narrower policy. Planning permission is not write permission.
6. **Implementation** — execute only actions within the granted scope, in isolated branches/workspaces where applicable. Keep changes small, attributable, and reproducible.
7. **Verification** — run relevant unit, integration, schema, static, security, build, and workflow checks; record skipped checks separately from passing checks.
8. **Independent review** — obtain required human/AI review from an independent reviewer; contributors do not self-approve their own work.
9. **Handoff** — publish artifacts, evidence, unresolved risks, and exact next decisions; do not silently merge, release, deploy, or activate.
10. **Learning/reconciliation** — compare expected and actual outcomes, capture reusable tests/fixtures/runbooks, and feed verified results back to ACDE.

The lifecycle may loop to discovery or planning when evidence changes. It must not loop indefinitely: every task has bounded attempts, time, resource budgets, and a terminal escalation state.

## Work item contract

The initial JSON Schema is `schemas/engineering-work-item.schema.json`. Each work item should include:

- stable ID and objective;
- resource references and scope boundaries;
- originating request and trace links;
- current disposition snapshot reference;
- acceptance criteria and validation plan;
- dependencies and ordered work packages;
- risk/impact classification;
- requested permissions and the separately resolved authorization reference;
- execution environment and toolchain constraints;
- status, timestamps, attempt budget, and checkpoints;
- changed artifacts and commit/PR/MR references;
- validation results, including skipped and blocked checks;
- independent review status and unresolved findings;
- final handoff and next decision.

Do not store credentials or secrets in work items. Use opaque secret references only where a separately authorized adapter requires them.

## Engine components

| Component | Responsibility |
|---|---|
| Intake normalizer | Convert requests into explicit objectives, constraints, and acceptance criteria without inventing requirements. |
| Resource resolver | Resolve provider-qualified repository, issue, PR/MR, workflow, package, and environment references. |
| Context/discovery adapter | Gather bounded read-only context from supported systems. |
| Disposition client | Consume ACDE snapshots and reject stale/unknown evidence where required. |
| Planner | Produce dependency-aware work packages, risk classification, and validation matrix. |
| Authorization client | Ask the existing #1011 gate about each operation; never implement a parallel bypass. |
| Executor adapters | Run approved local or provider-specific tasks with least privilege and explicit capability boundaries. |
| Verification engine | Run checks and normalize outcomes while retaining native logs and evidence references. |
| Review coordinator | Require independent review and track comments, resolution, and approval state. |
| Handoff/reporting | Summarize actual results, deviations, unresolved blockers, and next authorized step. |

## Agnostic adapter model

Adapters must declare capabilities rather than rely on provider-name assumptions. Examples include repository read, branch write, commit write, PR/MR create/update, CI read, artifact read, issue update, build, test, package, deploy, and release. Each capability declares whether it is read-only or mutating, required permissions, idempotency support, rate limits, and whether a dry-run exists.

A provider or toolchain without a capability must return an explicit unsupported result. Do not silently substitute a more privileged operation or infer that a successful dry run authorizes a live action.

## Execution and resource governance

- Use isolated branches/workspaces and bounded task scopes.
- Deduplicate repeated objectives and detect already completed work before creating new branches or PRs.
- Batch related edits while preserving reviewable commits and attribution.
- Respect existing quota, queue, forge-capacity, and agent-budget governors.
- Use bounded retries, backoff, checkpoints, and resumable work; do not create retry storms.
- Keep human-originated urgent work distinct from agent-generated workload.
- Preserve provider-native failure details and distinguish product defects from infrastructure, permission, quota, and transient failures.
- Record all operations and decisions in an audit trail without secrets.

## Relationship to ACDE and existing systems

ACDE provides the current evidence-backed disposition; AEE owns the engineering lifecycle. AEE must refresh disposition when dependencies or evidence change, but cannot rewrite source evidence. Existing specialist governors remain authoritative for quota, capacity, agent budget, synchronization, and authorization. The engineering engine coordinates them through declared contracts rather than replacing them.

## Safety and authority

- #1011 remains the sole global authorization boundary.
- Authorization is action-specific, repository/resource-specific, time-bounded, and revocable.
- A general request to “proceed” does not authorize merges, releases, deployments, production activation, credential rotation, protected dispatches, or mirror propagation.
- Independent review remains mandatory where required; the contributor cannot satisfy independent review.
- CI success is evidence, not approval. A green check does not authorize a merge or release.
- AEE must stop and request human direction when scope expands, evidence conflicts, acceptance criteria cannot be met, or a high-impact action is proposed without explicit authorization.
- No workflow may treat an AEE “complete” status as permission to perform a subsequent protected action.

## Delivery stages

1. Work-item contract, lifecycle vocabulary, and schema.
2. Offline plan validator and deterministic state transition tests.
3. Read-only discovery and ACDE integration.
4. Dry-run planning and validation matrix generation.
5. Isolated execution adapters for explicitly authorized low-impact repository changes.
6. Verification, independent-review, and handoff integration.
7. Provider/toolchain expansion after capability and permission review.

## Acceptance criteria

- Every work item has explicit scope, objective, and measurable acceptance criteria.
- State transitions are validated and auditable.
- Every mutating operation is separately checked against #1011.
- Unsupported capabilities and skipped checks are explicit.
- Attempts, duration, and resource budgets are bounded.
- Independent review and unresolved findings are visible.
- Completion never implies merge, release, deployment, or production authorization.
