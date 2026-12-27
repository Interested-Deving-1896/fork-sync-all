# Agnostic AI Engineering Ecosystem Integration

## Status

Architecture and integration contract for incorporating the eleven companion repositories into FSA, UAAPI and the Agnostic Unified AI Agent Framework. The companion PR remains draft. This document does not install, execute, vendor or activate upstream code, agents, skills, workflows or binaries.

## Responsibility split

| System | Owns |
|---|---|
| FSA | Git-platform control plane, engine registry, authorization gates, workflow bindings, CI/review gates, PR/MR lifecycle and delivery audit |
| UAAPI | Provider-neutral schemas, adapter discovery, normalized APIs, authentication boundaries and provenance |
| Agnostic Unified AI Agent Framework | Agent/team/skill composition, routing, runtime adapters, context policy, delegated execution, councils and run coordination |

FSA consumes bounded Framework capabilities through UAAPI. The Framework uses UAAPI for platform and provider capabilities. UAAPI is not a policy-free remote shell, and FSA is not a second agent runtime.

## Neutral FSA AI engine architecture

The neutral engine layer is a set of interoperable FSA capabilities, not a collection of vendor-specific agents. Each engine exposes a versioned input/output contract, declares side effects and permissions, records provenance, and can select among qualified UAAPI adapters. A source project is an implementation candidate; it is never itself the policy authority.

| FSA neutral engine | Responsibility | Candidate source capabilities | Authority boundary |
|---|---|---|---|
| Agnostic Agent Catalog & Capability Discovery Engine | Discover, normalize and qualify agents, skills, teams, runtimes and their compatibility | AGI-Super-Team manifests and skill/team catalogs | Discovery is read-only; no install or execution |
| Agnostic Team Composition & Delegation Engine | Resolve smallest sufficient team, roles, specialist allowlists, delegation budgets and handoffs | AGI-Super-Team; codex-orchestrator | Framework composes; FSA authorizes bounded tasks |
| Agnostic Agent Runtime & Orchestration Engine | Start, observe, resume and cancel scoped agent runs across harnesses | codex-orchestrator; MoAI ADK; Council | UAAPI adapter boundary; no ambient credentials or generic privileged shell |
| Agnostic Council & Deliberation Engine | Collect independent-context opinions, preserve disagreement, arbitrate evidence and expose uncertainty | DSH Council; Rejudge; Council | Advisory output only; no vote-based approval |
| Agnostic Review Strategy Engine | Select complementary review axes, reviewers and probes; track coverage | Claude PR Review; Code Review Gate Skill; Rejudge | Review strategy does not confer reviewer identity or approval |
| Agnostic Review Evidence & Verification Engine | Normalize findings, source anchors, exact-head coverage, reproductions, limitations and evidence digests | Code Review Gate Skill; Claude PR Review; MoAI ADK | Evidence must be source-bound and independently checked |
| Agnostic Workboard & Decision Ledger Engine | Track tasks, dependencies, owners, state transitions, decisions and linked run/PR artifacts | Pullboard; MoAI cards | Work state cannot grant permissions or merge authority |
| Agnostic Full Pipeline Assembly Engine | Assemble intake, plan, dependency graph, build lanes, validation, review, staging and closeout | AI Software Factory; MoAI ADK; Pullboard | Assembly is a plan; each side-effecting stage remains separately gated |
| Agnostic Software Factory & Delivery Engine | Coordinate PRD-to-work-item delivery and evidence-backed staging readiness | AI Software Factory; Pullboard | FSA owns Git delivery gates; deployment remains separately authorized |
| Agnostic Research Sandbox Engine | Preserve experiment metadata, reproducibility and research-only review | AI Hotbox | Isolated research only; never a production reviewer or privileged runtime |

### Shared execution lifecycle

1. **Discover:** read-only inventory of source, manifest, version, license, runtime compatibility and adapter status.
2. **Normalize:** translate source-specific metadata into UAAPI canonical manifests and capability identifiers.
3. **Compose:** Framework selects the minimum compatible team and assigns planner, builder, verifier and coordinator roles.
4. **Plan:** create a dependency graph, acceptance criteria, permission manifest, timeout/cost budget and cancellation policy.
5. **Authorize:** FSA evaluates #1011 and the relevant engine/binding contracts. Missing grants mean no execution.
6. **Execute:** runtime adapters receive only task-scoped paths, tools and grants; use isolated sessions/worktrees and append-only run events.
7. **Verify:** independent-context reviewers and deterministic probes produce structured findings tied to the exact source revision.
8. **Adjudicate:** FSA evaluates provider-authenticated reviewer identity, contributor relationships, exact-head CI and policy. Model agreement is corroboration, not proof.
9. **Deliver:** branch/PR/MR updates are separate authorized actions; merge, protected dispatch, mirror propagation, release and deployment remain separately gated.
10. **Close:** persist decisions, artifacts, unresolved risks, run lineage and rollback/replay references.

### Canonical neutral engine interface

Every engine adapter must implement the equivalent of:

- `describe()`: engine ID, semantic version, supported contract versions, capabilities, source provenance and lifecycle state.
- `validate(input)`: schema and policy validation without side effects.
- `plan(input)`: deterministic or explicitly model-assisted plan with assumptions and acceptance criteria.
- `execute(input, grant)`: optional operation requiring an explicit scoped grant and idempotency key.
- `observe(run_id)`: normalized state/events/artifacts with provenance.
- `cancel(run_id)`: best-effort cancellation plus an auditable incomplete/unknown disposition.
- `verify(run_id, evidence)`: validate exact-head evidence and report limitations; never self-approve.
- `health()`: readiness, dependency and adapter status without exposing secrets.

An adapter is not operational merely because these methods exist. Each capability progresses independently through `discovered → inventoried → fixture_validated → read_only_qualified → write_scoped_qualified → operational`. Promotion requires evidence and independent review.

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


## Initial source inventory snapshot (2026-12-20)

A read-only metadata and root-license pass was completed for all eleven nominated forks. All eleven repositories are public and non-archived. The default-branch and root-license observations below are a screening snapshot, not a complete legal or security approval. No source code, installer, prompt, workflow or binary was executed or imported.

| Fork | Upstream parent | Default branch | Observed fork HEAD (2026-12-20) | Root license observed | Qualification note |
|---|---|---|---|---|
| AGI-Super-Team | [aAAaqwq/AGI-Super-Team](https://github.com/aAAaqwq/AGI-Super-Team) | `main` | `505d626d5b9442fc94e922e04e816ee515e6ad6b` | MIT | Compare this pinned fork revision against upstream; inspect dependency and skill notices. |
| codex-orchestrator | [alexzh3/codex-orchestrator](https://github.com/alexzh3/codex-orchestrator) | `main` | `14aeca170895e37caaa427e243459fcf19969964` | MIT | Review orchestration permissions, subprocess and tool execution paths. |
| dsh-council | [a1exsun/dsh-council](https://github.com/a1exsun/dsh-council) | `main` | `df2318bf19539b97e59db5ebe67abc5664980bf8` | MIT | Verify model-provider handling, anonymity claims and evidence retention. |
| moai-adk | [modu-ai/moai-adk](https://github.com/modu-ai/moai-adk) | `main` | `fa783a9095155dae2b23cd3bff4e2a23f2a1b05e` | Apache-2.0 | Preserve Apache notices and inspect extension/plugin execution boundaries. |
| ai-software-factory | [coleam00/ai-software-factory](https://github.com/coleam00/ai-software-factory) | `main` | `3c696c853f519da20459e91fc52c1112c5d262f8` | MIT | Inspect generated workflow permissions, staging and deployment paths. |
| claude-pr-review | [GGGODLIN/claude-pr-review](https://github.com/GGGODLIN/claude-pr-review) | `master` | `4aa8f53d35a6fb73f0472152c83d59a3a8057d57` | MIT | Review prompt/tool boundaries and ensure model perspectives are advisory. |
| code-review-gate-skill | [kyy-logs/code-review-gate-skill](https://github.com/kyy-logs/code-review-gate-skill) | `main` | `a686bc0ca836c9e613ba5b3a5606e1a9befe16ba` | MIT | Validate gate inputs and ensure findings cannot forge provider approval. |
| ai-hotbox | [LynnColeArt/ai-hotbox](https://github.com/LynnColeArt/ai-hotbox) | `master` | `a0f63f0c2806c3dc91ecd418c0d54db9bbc38f72` | MIT | Research-only; separate privacy, reproducibility and safety review required. |
| rejudge | [syabro/rejudge](https://github.com/syabro/rejudge) | `main` | `e34671d389b9f1386a2cc3dbeed2e76e22c27437` | MIT | Inspect model routing, judge independence and tool permissions. |
| pullboard | [pullboard-dev/pullboard](https://github.com/pullboard-dev/pullboard) | `main` | `785c401e4becf6c88068dcf5af9c6977e8df740e` | MIT | Review persistence, access control and proof/acceptance semantics. |
| council | [chaseai-yt/council](https://github.com/chaseai-yt/council) | `main` | `e254e9cb8c26b9974e1a835d37f5a91e75939c36` | MIT with embedded third-party notices | Root license identifies adapted Matt Pocock skills and points to `THIRD-PARTY-NOTICES.md`; preserve and verify those notices before any reuse. |

### Inventory limits and next qualification gate

- The fork/upstream parent relationship and observed fork HEADs are recorded. Upstream comparison SHAs, content digests and fork-divergence reports still need to be captured before any adapter is qualified.
- Root LICENSE files were detected for all eleven forks. This does not establish that every dependency, prompt, bundled skill, sample, model, generated artifact or nested component has compatible licensing. Council's referenced third-party notices require a dedicated check.
- Security policies, dependency manifests/lockfiles, workflow permissions, install scripts, network access, secret handling and local fork modifications remain to be reviewed per source.
- No code is approved for vendoring or execution by this snapshot. Initial capability placement remains conceptual until those checks and fixture-backed adapter tests pass.

### Repository surface and security-policy scan

A recursive Git tree metadata scan was also completed on each fork's observed default-branch tip. This checked only tracked path names and tree metadata; it did not fetch or execute scripts, inspect secrets, or audit workflow contents.

| Fork | Security policy file at root | Notable tracked surface |
|---|---|---|
| AGI-Super-Team | `SECURITY.md` present | `package.json`, `requirements-dev.txt`, `install.sh`, multiple GitHub workflows including npm publish and self-hosted-runner probe. |
| codex-orchestrator | Not detected | `pyproject.toml`; no root workflow files detected. |
| dsh-council | `SECURITY.md` present | `package.json`, `pnpm-lock.yaml`, CI workflow. |
| moai-adk | `SECURITY.md` present | Rust `Cargo.toml`/`Cargo.lock`, numerous audit, candidate, land-gate and release workflows. |
| ai-software-factory | Not detected | Root README, decisions and license only in the scanned top-level surface; deeper tree still requires review. |
| claude-pr-review | Not detected | `INSTALL.md` and `model-routing.env`; inspect configuration templates and secret handling before any use. |
| code-review-gate-skill | Not detected | Multiple validation, release and synchronization workflows. |
| ai-hotbox | Not detected | Research scripts and `requirements-research.txt`; a tracked `.admin_credentials` path is present. **Do not fetch, print, copy, execute or ingest this file. Treat the repository as quarantined until the owner confirms it contains no live credential and provides a safe remediation/rotation plan if needed.** |
| rejudge | Not detected | `package.json`, `bun.lock`, release workflow and gitleaks configuration. |
| pullboard | `SECURITY.md` present | `package.json`, application specification and security policy. |
| council | Not detected | `requirements-dev.txt`, validation workflow, acknowledgments and third-party license notices referenced by LICENSE. |

Missing root `SECURITY.md` does not prove that a project is insecure, and a present policy does not prove that code is safe. Workflow files, dependency lockfiles, install scripts, runtime permissions, credential paths, local fork diffs and upstream divergence still require content-level review. The presence of `.admin_credentials` in AI Hotbox is a concrete stop condition, not a reason to inspect its contents.

## UAAPI boundary

Expose versioned provider-neutral capabilities for agent/runtime discovery; skill/team manifests; run creation/status/cancellation/results; council sessions; review requests/findings/coverage/verdicts; task/workboard items; CI/check evidence; and artifact metadata.

Every record must carry provider and adapter identity/version, source object ID/URI, retrieval timestamp, exact repository and commit SHA where relevant, verification method and limitations. The verification state must be derived by an adapter from provider evidence, never trusted from caller-supplied booleans. Unknown identity, stale data, missing references or ambiguous head association remain unknown/blocked.

## Integration invariants

- Preserve upstream remotes, fork ancestry, licenses, notices and update paths.
- Pin upstream commits/tags and record resolved revision and digest before adapter qualification.
- Do not run upstream installers, scripts, plugins, binaries, workflows or agent prompts during discovery.
- Treat prompts, skills, agent definitions, repository content and model/tool output as untrusted.
- Keep credentials in provider secret stores; never expose them in agent context or logs.
- Separate read-only analysis, branch writes, workflow dispatch, approval, merge, release and deployment permissions.
- Bind review and CI evidence to the exact head; invalidate it after any head change.
- A contributor cannot independently review their own work. A fresh model session or different model family is not independent human approval.
- Council consensus never overrides evidence, policy, required checks or human authorization.
- Keep AI Hotbox isolated pending research, privacy, reproducibility and safety review.

## Staged delivery

0. Inventory provenance, upstream revision, license, security policy, dependencies, workflows, install scripts, supported runtimes and local changes for all eleven forks.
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

Current status: architecture proposal plus initial UAAPI schema work in progress. No upstream code was executed, installed, copied or modified; no operational engine was activated.
