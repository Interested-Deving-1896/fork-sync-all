# Agnostic AI Engineering Ecosystem Integration

## Status

Architecture proposal for incorporating the eleven companion repositories into FSA, UAAPI and the Agnostic Unified AI Agent Framework. This change is documentation only. It does not install, execute, vendor or activate upstream code, agents, skills, workflows or binaries.

## Responsibility split

| System | Owns |
|---|---|
| FSA | Git-platform control plane, engine registry, authorization gates, workflow bindings, CI/review gates, PR/MR lifecycle and delivery audit |
| UAAPI | Provider-neutral schemas, adapter discovery, normalized APIs, authentication boundaries and provenance |
| Agnostic Unified AI Agent Framework | Agent/team/skill composition, routing, runtime adapters, context policy, delegated execution, councils and run coordination |

FSA consumes bounded Framework capabilities through UAAPI. The Framework uses UAAPI for platform and provider capabilities. UAAPI is not a policy-free remote shell, and FSA is not a second agent runtime.

## Source-to-capability map

| Repository | Observed capability | Primary placement | FSA use |
|---|---|---|---|
| [AGI-Super-Team](https://github.com/Interested-Deving-1896/AGI-Super-Team) | Versioned roles, specialists, outcome teams, skills and multi-client adapters | Framework team/role/skill catalog | Team profiles and bounded assignments |
| [codex-orchestrator](https://github.com/Interested-Deving-1896/codex-orchestrator) | Claude/Codex scoped orchestration, monitoring, handoffs and independent review | Framework runtime adapter | Agent execution and review jobs |
| [dsh-council](https://github.com/Interested-Deving-1896/dsh-council) | Independent model answers, anonymous peer review and arbitration | Framework council adapter | Deliberation evidence, never vote-only approval |
| [moai-adk](https://github.com/Interested-Deving-1896/moai-adk) | Plan/implement/verify/audit lifecycle, work cards, worktrees and scoped writes | Framework workflow adapter | Map stages to FSA task, validation and review |
| [ai-software-factory](https://github.com/Interested-Deving-1896/ai-software-factory) | PRD-to-issues, dependency-aware parallel work, independent review and staging feedback | FSA software-factory profile; Framework workflows | Intake, planning, staging evidence and guarded PR flow |
| [claude-pr-review](https://github.com/Interested-Deving-1896/claude-pr-review) | Multi-axis review perspectives and cross-verification | Framework reviewer strategy | Structured findings for independent-review engine |
| [code-review-gate-skill](https://github.com/Interested-Deving-1896/code-review-gate-skill) | Static-first probes, evidence-backed findings and JSON-derived gate | Framework review skill; UAAPI evidence adapter | Candidate evidence producer for review/merge readiness |
| [ai-hotbox](https://github.com/Interested-Deving-1896/ai-hotbox) | Experimental peer-review and model-behaviour research | Isolated research sandbox only | No production/privileged CI use pending separate safety review |
| [rejudge](https://github.com/Interested-Deving-1896/rejudge) | Multi-model review panel and judge with constrained reviewer tools | Framework review/council adapter | Optional second-opinion evidence |
| [pullboard](https://github.com/Interested-Deving-1896/pullboard) | Agent work queue, decision ledger, builder/verifier cycle and proof-based acceptance | FSA workboard adapter; Framework execution adapter | Work items and states become FSA task/run records |
| [council](https://github.com/Interested-Deving-1896/council) | Cross-model second opinions, dialogue, handoff, plan review and cold-check | Framework cross-family council adapter | Optional plan/review/build evidence |

These projects overlap. Implement interchangeable adapters against shared contracts rather than hard-coding one tool or copying all repositories into FSA.

## Proposed FSA capabilities

1. Agnostic Agent Orchestration Engine: dispatch bounded tasks to Framework runtimes through UAAPI; record run IDs, scope, grants, timeouts and outputs.
2. Agnostic Full Pipeline Assembly Engine: assemble intake, dependency graph, plan, validation, reviewer requirements and delivery stages; planning does not bypass authorization.
3. Agnostic Independent Review Engine: evaluate reviewer independence, exact-head evidence, findings, coverage and disposition. Model plurality is not proof of independent human approval.
4. Agnostic Review Evidence Engine: normalize findings, probe coverage, provenance, limitations and reproducible evidence.
5. Agnostic Workboard/Task Ledger Engine: synchronize work items, dependencies, state transitions and decisions; board state never grants authorization.
6. Agnostic Software Factory Engine: connect PRD/intake, issues, build lanes, validation, staging and release readiness with human decision points.

All engines remain pending until accepted under the FSA engine registry (#1168) and workflow binding authority (#1175). Start with offline fixtures and read-only adapters. No engine approves or merges its own work.

## UAAPI boundary

Expose versioned provider-neutral capabilities for agent/runtime discovery; skill/team manifests; run creation/status/cancellation/results; council sessions; review requests/findings/coverage/verdicts; task/workboard items; CI/check evidence; and artifact metadata.

Every record must carry provider and adapter identity/version, source object ID/URI, retrieval timestamp, exact repository and commit SHA where relevant, verification method and limitations. Unknown identity, stale data, missing references or ambiguous head association remain unknown/blocked.

## Integration invariants

- Preserve upstream remotes, fork ancestry, licenses, notices and update paths.
- Pin upstream commits/tags and record resolved revision and digest.
- Do not run upstream installers, scripts, plugins, binaries, workflows or agent prompts during discovery.
- Treat prompts, skills, agent definitions, repository content and model/tool output as untrusted.
- Keep credentials in provider secret stores; never expose them in agent context or logs.
- Separate read-only analysis, branch writes, workflow dispatch, approval, merge, release and deployment permissions.
- Bind review and CI evidence to the exact head; invalidate it after any head change.
- A contributor cannot independently review their own work. A fresh model session or different model family is not independent human approval.
- Council consensus never overrides evidence, policy, required checks or human authorization.
- Keep AI Hotbox isolated pending research, privacy, reproducibility and safety review.

## Staged delivery

0. Inventory provenance, upstream revision, license, security policy, dependencies, workflows, supported runtimes and local changes for all eleven forks.
1. Define shared schemas for agent, skill, team, task, run, council, review, finding, evidence, verdict and artifact.
2. Build offline fixture-backed adapters; test provenance, stale-head rejection, identity uncertainty, cancellation, replay and no-side-effect defaults.
3. Add read-only provider evidence collectors; verify identity, membership, review state and checks from provider sources.
4. Qualify scoped execution in isolated worktrees only after policy, containment and cancellation tests.
5. Promote capabilities individually after independent review, end-to-end dry-runs, audit and human acceptance.

## Acceptance criteria

- Every source is pinned and license/provenance checked; no unreviewed vendoring.
- UAAPI schemas and Framework adapters pass offline fixture tests.
- FSA registrations and bindings pass #1168/#1175 validation.
- Review evidence is exact-head and provenance-aware; unknowns fail closed.
- No self-approval, secret exposure, automatic merge or unreviewed provider writes.
- Each adapter has owner, lifecycle state, support status and rollback plan.

Current status: documentation proposal only. No upstream code was executed, installed, copied or modified; no operational engine was activated.