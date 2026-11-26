# Repository Surface Engine Map

## Purpose

FSA should provide first-class, provider-neutral coverage for the repository-management surfaces exposed by GitHub and comparable forges. The GitHub repository navigation is a useful discovery map, not an instruction to reproduce GitHub's internal product boundaries or to create isolated one-off engines.

This document maps each visible surface to an FSA engine boundary, identifies existing foundations, and defines the shared contracts required for safe end-to-end operation. The mapping is architectural: a listed engine is not considered implemented merely because a workflow, API endpoint, configuration file, or UI tab exists.

## Design principles

1. **One provider-neutral domain contract per responsibility.** GitHub, GitLab, and future forges are adapters; provider-specific fields stay at adapter boundaries.
2. **Reuse existing FSA foundations.** Do not duplicate authentication, API transport, origins/provenance, authorization, lifecycle evidence, checkpoints, operation envelopes, or workflow dispatch.
3. **Read before write.** Inventory, inspect, plan, validate, authorize, execute, verify, and record. Read-only discovery and dry-run are the initial defaults.
4. **Fail closed on uncertainty.** Missing scopes, incomplete pagination, stale data, unknown identities, unsupported provider operations, and ambiguous results remain explicit unknown/incomplete states.
5. **Separate observation from mutation.** An engine may report drift or propose an action without having permission to apply it.
6. **No UI-driven authority.** Dashboard, CLI, TUI, API, and workflow surfaces are clients of the same contracts; none is an independent source of truth.
7. **No automatic cross-forge writes.** Canonical-source and downstream-mirror writer boundaries remain explicit and separately authorized.

## Surface-to-engine mapping

| Repository surface | FSA engine boundary | Responsibilities and capabilities | Existing foundations / implementation status |
|---|---|---|---|
| **Code** | **Repository Content & Git Data Engine** | Repository metadata and tree inventory; blobs, trees, commits, refs, branches and tags; content browsing and retrieval; code search where provider APIs support it; archive/export; provenance and immutable revision addressing. | Git/platform connector and Git data APIs, clone/import/export, branch/commit lifecycle, GitFS assessment, and repository-intelligence work exist. These are distributed foundations, not proof of a unified surface engine. |
| **Issues** | **Issue Lifecycle Engine** | Discover and normalize issues; labels, milestones, forms, assignees, comments, links, state transitions, deduplication, triage, and issue-to-work relationships. | Issue templates, issue automation and governance exist. Inventory current issue engines before adding another; consolidate rather than duplicate. |
| **Pull requests** | **Pull Request Lifecycle Engine** | PR discovery, branch relationships, changed-file evidence, reviews, review threads, checks, merge readiness, update-branch planning, merge policy, and post-merge verification. | PR automation, branch refresh, review governance, Commit Lifecycle Engine, and execution-bound commit writer are existing components. Merge authority remains separately gated. |
| **Agents** | **Agent Runtime & Accountability Engine** | Agent/provider registry, capability discovery, model and runner profiles, budgets, tool permissions, task delegation, provenance, audit trails, review, and accountable handoff. | Agent skills, budget governor, capability discovery, harness/runner profiles, and accountability work exist. Preserve separation between agent capability and permission to mutate a repository. |
| **Discussions** | **Discussion & Community Engine** | Discussion categories, threads, answers, comments, reactions, moderation evidence, community-to-issue/PR conversion, and cross-forge discussion bridges. | AI discussion bridge proposals and workflows exist. A complete provider-neutral discussion lifecycle and moderation boundary are not yet established. |
| **Actions** | **Workflow & Automation Engine** | Workflow inventory, definitions, triggers, schedules, dispatch plans, run/job/artifact/log evidence, concurrency, quotas, cancellation, retries, and post-run verification. | Workflow Dispatch Engine, workflow groups, runner orchestration, quota controls, CI validation, and operational event contracts are in progress. Dispatch/retry/cancel remain guarded operations. |
| **Projects** | **Project Planning & Portfolio Engine** | Project boards, fields, views, item status, roadmap/portfolio relationships, issue/PR linkage, milestones, iteration and cross-repository planning. | Repository project support and Ona project synchronization exist. They do not by themselves establish a complete provider-neutral Projects lifecycle. |
| **Wiki** | **Wiki & Knowledge Engine** | Wiki page inventory, revision history, content sync/export, navigation, link integrity, provenance, conflict handling, and optional conversion to/from FSA documentation systems. | Repository wiki capability is enabled and a historical wiki-sync skeleton PR exists. No complete wiki engine should be claimed from that alone. |
| **Security and quality** | **Security & Quality Posture Engine** | Security alerts and advisories, dependency risk, code scanning, secret scanning evidence, policy status, quality gates, test/coverage results, accessibility, compliance evidence, exception lifecycle, and remediation tracking. | Dependency Risk Audit and Technical Debt Engine foundations, security tooling, accessibility checks, and CI validation exist. Ingest specialist evidence; do not duplicate scanners or equate missing coverage with zero findings. |
| **Insights** | **Repository Insights & Observability Engine** | Repository activity and health trends, contribution and review flow, CI reliability, release/deployment outcomes, dependency/quality trends, operational telemetry, and explainable dashboards. | Workflow cost/telemetry, status and operational reporting, and unified operator-surface architecture exist. A complete insights read model with freshness, coverage, and provenance remains to be built. |
| **Settings** | **Repository Policy & Settings Engine** | Declarative repository settings, feature availability, branch/ruleset policy, merge strategy, collaboration controls, security settings, templates, metadata, drift detection, and guarded reconciliation. | `config/repo-settings.yml` and `scripts/manage-repo-settings.sh` provide a settings foundation. The current declared field set does not yet cover all settings in this map. |

## Shared services — not eleven separate copies

Every surface engine must consume shared FSA contracts rather than implementing its own versions of:

- **Origins and provenance:** canonical repository identity, upstream/fork/mirror relationships, source revision, provider identity, and evidence source.
- **Multi-API and platform connector:** normalized requests, pagination, rate-limit handling, capability negotiation, and provider-specific adapters.
- **Authorization and accountability:** canonical authorization gate, scoped actor identity, action class, approval evidence, and immutable audit record.
- **Lifecycle and operation envelope:** discover → plan → validate → authorize → execute → verify → record, with preflight/postflight evidence.
- **Checkpoint and resumability:** durable operation IDs, idempotency keys, checkpoints, budgets, and safe recovery.
- **Read model and operator surfaces:** one provenance-aware read model consumed by API, CLI, TUI, GUI, dashboard, and workflows.
- **Workflow/runner orchestration:** execution scheduling and runner allocation are shared infrastructure, not duplicated inside every surface engine.

## Newly enabled repository settings

The user reports enabling these settings on the canonical FSA GitHub repository:

### Release immutability

Treat this as a release-governance capability, not simply a checkbox in Settings. The Release Lifecycle/Policy capability should inventory release immutability support, capture the provider's effective state, bind published assets and provenance to immutable release identity, verify the release after publication, and reject destructive replacement/deletion paths where the provider guarantees immutability. Do not claim that all release assets are immutable without checking the provider's exact semantics and current repository state.

### Social preview

Treat social preview as repository presentation metadata. The Settings Engine should expose read/validate/plan capabilities for image presence, supported dimensions/format, accessibility/branding review, and metadata drift. The presentation renderer may generate a proposed image, but applying it is a separately authorized repository-settings mutation.

### Template repository

Treat template status as a project-bootstrap input. The Project Creation/Template Engine should discover eligible templates, validate their manifest and required files, preserve template provenance, support controlled variable substitution, and verify the created repository's initial state. Template status does not itself authorize repository creation or post-creation settings changes.

The live repository metadata currently reports `is_template=true`, `has_issues=true`, `has_projects=true`, `has_wiki=true`, and `has_discussions=true`. This confirms those API-visible feature flags at the time of inspection. The repository metadata response does not establish the effective release-immutability state or whether the social-preview image is populated; those require their own read/verification paths.

## Recommended implementation sequence

1. **Inventory and contract mapping:** enumerate current scripts, workflows, APIs, configs, tests, PRs, and provider capabilities for all eleven surfaces. Record existing owners and avoid duplicate engines.
2. **Shared read-only registry:** add a versioned surface/capability registry with provider support, evidence source, coverage, freshness, permission requirements, mutation class, and implementation maturity.
3. **Close the highest-risk gaps:** settings policy coverage, Actions evidence/dispatch safety, issue/PR lifecycle integration, and security/quality evidence completeness.
4. **Build missing domain foundations:** Discussions, Projects, Wiki, Insights, and unified Code surface contracts, each with offline validators and provider-neutral tests.
5. **Integrate template and release governance:** connect template discovery to Project Creation and release immutability to release lifecycle verification; include social preview in repository presentation/settings.
6. **Unify operator surfaces:** expose the same read model and guarded operations through the FSA API, CLI, TUI, dashboard, and workflows.
7. **End-to-end verification:** test provider capability negotiation, pagination, incomplete evidence, stale state, authorization denial, dry-run dominance, idempotency, checkpoints, postflight verification, and audit recording. Live mutations require their own explicit authorization.

## Definition of done

A surface is complete only when it has:

- a versioned provider-neutral contract and documented provider capability matrix;
- read-only discovery with pagination, provenance, freshness, and explicit completeness;
- deterministic plan/validate behavior and offline tests;
- authorization and mutation-class enforcement before any write;
- idempotent execution, bounded retries, checkpoints, and safe failure handling where mutation is supported;
- postflight verification and durable audit evidence;
- integration with the shared operator read model and the Full Pipeline Workflow Group;
- documentation that distinguishes implemented, provider-supported, unavailable, and not-yet-verified capabilities.

A navigation tab, API endpoint, successful workflow run, or enabled repository setting alone is not sufficient evidence of engine completion.
