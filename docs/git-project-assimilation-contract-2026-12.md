# Git Project Assimilation Contract

**Status:** research baseline; draft implementation proposal  
**Target:** `Interested-Deving-1896/fork-sync-all`  
**Source inventory date:** 2026-12-27  
**Branch:** `research/git-project-assimilation-2026-12-27`

## 1. Objective

Assimilate the reusable capabilities represented by the ten listed repositories into FSA's existing engine, registry, workflow, audit, and governance architecture. This is capability assimilation, not a blanket source-code import or a request to run bulk synchronization.

FSA already contains substantial overlapping functionality, including the Branch Synchronization Engine (#983), branch topology and PR refresh paths, `sync-all-forks.sh`, `sync-forks.sh`, `sync-fsa-forks.sh`, `sync-registered-imports.sh`, `verify-fork-integrity.sh`, `upstream-commits.sh`, `upstream-prs.sh`, workflow synchronization configuration, and related tests. New work must extend or consolidate those paths rather than create parallel competing implementations.

## 2. Source inventory and disposition

The inventory below is based on each repository's public metadata, default-branch tree, and available README/license information. A missing license is not permission to copy, modify, or redistribute source.

| Source repository | Observed capability | Declared license / provenance | Proposed FSA disposition |
|---|---|---|---|
| [GitHub-Fork-Updater-alt](https://github.com/Interested-Deving-1896/GitHub-Fork-Updater-alt) | Python GitHub API account-wide fork discovery and default-branch `merge-upstream`; reports updated/up-to-date/failed states | Fork of `abatsakidis/GitHub-Fork-Updater`; repository metadata has no SPDX license. README's informal permission language is not a license grant. | Extract requirements only. Compare with existing FSA fork inventory/sync. Do not copy source until upstream and rights are clarified. |
| [github-active-repo-finder](https://github.com/Interested-Deving-1896/github-active-repo-finder) | Recursive fork/branch discovery and compare-API analysis to find active forks of neglected projects | Fork of `ReSearchITEng/github-active-repo-finder`; Unlicense declared | Candidate for read-only Fork Discovery & Activity Analysis adapter, with pagination, quotas, resumability, branch-name handling, and bounded concurrency tests. |
| [resync-fork](https://github.com/Interested-Deving-1896/resync-fork) | Python utility to refresh an outdated fork | Fork of `mikeysan/resync-fork`; MIT | Treat as historical implementation/reference. Compare semantics with FSA's existing branch/upstream planner; do not create a second writer. |
| [fork-version](https://github.com/Interested-Deving-1896/fork-version) | TypeScript CLI for conventional-commit parsing, version calculation, changelog generation, multiple file managers, and Git-host detection | Fork of `eglavin/fork-version`; MIT | Candidate for optional Version & Changelog adapter/skill. Preserve standalone package boundary; inspect dependency tree and CLI behavior before any code reuse. |
| [GitHub-Workflow-Updater-Extension](https://github.com/Interested-Deving-1896/GitHub-Workflow-Updater-Extension) | VS Code extension to pin, lock, and update GitHub Actions; includes workflow parser, GitHub API client, lockfile service, and tests | Fork of `OWASP/GitHub-Workflow-Updater-Extension`; MIT | Candidate for FSA workflow dependency inventory/lockfile validation contract. Keep editor UI separate from FSA engine; do not run workflow updates automatically. |
| [githubwatcher](https://github.com/Interested-Deving-1896/githubwatcher) | Legacy Ruby/Growl daemon monitoring repository watchers, forks, issues, and updates | Fork of `DAddYE/githubwatcher`; no declared license; last upstream activity is old | Treat as behavior reference only. Reimplement any needed read-only event/metric collection from current provider APIs; do not copy legacy code or daemon model. |
| [gitlab-time-tracker](https://github.com/Interested-Deving-1896/gitlab-time-tracker) | GitLab CLI timekeeping for issues/MRs, synchronization, reporting, CSV/Markdown/invoice outputs | Fork of `ndu2/gitlab-time-tracker`; GPL-2.0 declared in repository | Keep as an external optional tool/provider integration. GPL-2.0-only compatibility with FSA GPL-3.0 must be resolved by legal/license review before any source incorporation. No code copied. |
| [Github-Ranking](https://github.com/Interested-Deving-1896/Github-Ranking) | Daily GitHub stars/forks rankings and historical CSV snapshots across languages | Fork of `EvanLi/Github-Ranking`; MIT | Candidate for a bounded read-only repository discovery/metrics data source. Do not import its large historical CSV corpus or present popularity as quality/security evidence. |
| [Fork-Sync-With-Upstream-action](https://github.com/Interested-Deving-1896/Fork-Sync-With-Upstream-action) | GitHub Action to synchronize selected target branches from upstream; includes scripts and committed `node_modules` | Fork of `aormsby/Fork-Sync-With-Upstream-action`; MIT | Compare branch semantics and safeguards with FSA's planner. Reuse only reviewed source; exclude committed dependency tree and pin all third-party Actions. |
| [github-fork-updater](https://github.com/Interested-Deving-1896/github-fork-updater) | PowerShell fork updater with GitHub API calls, update scripts, tests, and workflow automation | Fork of `gh-actions-governance/github-fork-updater`; MIT | Candidate for a PowerShell provider adapter/compatibility fixture. Reconcile with FSA's provider-neutral contracts; no separate policy or privileged writer. |

## 3. FSA capability mapping

| Capability | Existing FSA surface | Assimilation direction |
|---|---|---|
| Fork inventory and upstream identity | fork sync scripts, registered imports, provider inventory | Normalize repository identity, parent/upstream, default branch, visibility, archive state, and completeness evidence into one inventory contract. |
| Active fork discovery | Branch topology, compare APIs, upstream evidence | Add a read-only discovery planner that examines all relevant branches/forks with quota-aware pagination and resumable snapshots. |
| Fork resynchronization | Branch Synchronization Engine (#983), sync scripts | Use one planner and policy gate. Separate plan from execution; require fresh SHA checks and authorization at the writer boundary. |
| Workflow pinning/lockfiles | workflow-sync config and existing workflow governance | Add a read-only action/reusable-workflow inventory and lockfile drift report; never auto-update privileged workflow references. |
| Version/changelog automation | release/version scripts and release governance | Define a provider-neutral version proposal contract and optional adapter; require explicit release authorization for tags/publications. |
| Repository watch/activity | polling, audit, quota/watchdog workflows | Normalize events and metrics; deduplicate, rate-limit, retain provenance, and avoid notification storms. |
| Repository rankings | audit/discovery inputs | Optional discovery signal only; never use stars/forks as a trust, safety, maintenance, or merge-readiness score. |
| GitLab time tracking | GitLab provider integration | Keep a separate opt-in time-tracking connector; no time-entry writes or billing/report exports without explicit user action. |

## 4. Proposed FSA engine boundaries

1. **Fork Discovery & Inventory Engine** — read-only enumeration of owned forks, parent/upstream metadata, branches, and candidate active forks. Emits complete/incomplete snapshots.
2. **Fork Relationship & Activity Analysis Engine** — compares exact branch SHAs and commit ancestry; identifies active candidate forks and evidence gaps. It does not select a new canonical upstream or alter repository ownership.
3. **Upstream Synchronization Planner** — consumes revision-pinned snapshots and produces deterministic plans. It delegates to the existing Branch Synchronization Engine and does not duplicate its classification logic.
4. **Workflow Dependency Governance Engine** — inventories `uses:` references and reusable workflow calls, validates immutable pins and lockfile coverage, and proposes—not applies—updates.
5. **Version & Changelog Proposal Engine** — derives proposed semantic versions/changelog entries from validated commit history; release/tag/publish actions remain separately gated.
6. **Repository Activity & Metrics Engine** — collects provider-neutral watch/fork/issue/commit/activity metrics with explicit freshness and provenance; metrics are not trust signals.
7. **GitLab Time Tracking Adapter** — optional external connector, isolated from core FSA and licensed-code import.

These may be sub-capabilities of existing engines rather than seven new top-level engines. The architecture review must decide this after mapping existing registries and workflow contracts.

## 5. Required common contracts

- Provider-neutral repository identity: provider, host, owner, name, immutable repository ID where available.
- Upstream identity must be explicit and distinct from a default branch; fork parent metadata can be missing or stale.
- Branch snapshots include exact observed SHAs, timestamps, pagination completeness, quota state, and provider request provenance.
- Compare results must identify the exact base/head SHAs they describe. Unknown, stale, truncated, or inconsistent evidence blocks planning.
- Discovery and analysis are read-only. Plans are deterministic and machine-readable.
- Every write adapter re-reads current refs immediately before mutation, checks expected SHAs, revalidates #1011 authorization and allowlists, and reads back the result.
- Workflow references must be pinned to immutable commit SHAs or validated through the approved lockfile contract; reusable workflows and nested action references are included.
- Third-party actions, scripts, package dependencies, generated files, and data sets require per-component provenance, license, version, checksum, and security review.
- Metrics carry source and observation timestamps, are rate-limited, and are not interpreted as security/quality/reliability scores.
- GitLab time entries, notifications, releases, tags, repository writes, and mirror operations are explicit side effects, never implicit consequences of a read or plan.

## 6. Security and governance requirements

- Preserve FSA Global Authorization Gate #1011 default-deny semantics.
- No broad PAT scopes, embedded tokens, token arguments in process listings, or secrets in logs. Prefer existing approved credential abstractions and least-privilege provider scopes.
- Do not treat upstream workflow files or repository-controlled scripts as trusted merely because the source is a fork or is owned by the same account.
- Workflow updater must not execute downloaded actions, workflow scripts, extension code, or package lifecycle hooks during inventory.
- Fork synchronization must never overwrite fork-only commits, force-push, or silently choose a new upstream. Divergence and ambiguous ancestry require manual review.
- Enforce pagination completeness, rate-limit/quota preflight, bounded retries with jitter, timeouts, cancellation, idempotency, and explicit partial-failure reporting.
- Avoid logging personal access tokens, private repository names, time-entry descriptions, or sensitive issue/MR content.
- No automated billing/invoice submission, external notifications, issue/MR comments, tag/release publication, merge, deploy, or mirror propagation in this tranche.

## 7. Licensing and provenance gates

- MIT and Unlicense sources may be evaluated for reuse subject to retaining required notices and reviewing the exact upstream revision and all bundled assets/dependencies.
- The GPL-2.0 GitLab time-tracker is not to be copied into or linked into FSA's GPL-3.0 codebase until compatibility is explicitly established. Keep an API/process boundary as the default integration model.
- Repositories with no license declaration (`GitHub-Fork-Updater-alt`, `githubwatcher`) are not eligible for source incorporation. Their functional requirements can guide an independent clean-room implementation, with no copied expressive code.
- The fork status of each listed repository means the upstream parent's license and notices must also be checked. Repository-level SPDX metadata is not a substitute for file-level provenance and dependency review.
- Exclude generated rankings/CSV snapshots and vendored `node_modules` unless a separate data/dependency review establishes necessity and provenance.

## 8. Staged implementation and acceptance

### Stage 0 — Baseline (this PR)
- Record all ten source repositories, capability, fork parent, default branch, license metadata, and preliminary disposition.
- Map overlap with existing FSA engines/scripts/workflows.
- Define safety, provenance, licensing, and staged acceptance requirements.

### Stage 1 — Read-only inventory and discovery
- Inspect source implementations, tests, workflows, dependencies, and upstream history in detail.
- Define a versioned provider-neutral fork inventory and activity snapshot schema.
- Add fixture-driven tests for pagination, incomplete results, stale upstream metadata, missing branches, non-default active branches, quota exhaustion, and compare API errors.
- Add deterministic read-only discovery/reporting with no provider writes.

### Stage 2 — Planner consolidation
- Integrate discovery evidence with Branch Synchronization Engine (#983).
- Ensure one canonical planner for fork and PR branch ancestry; do not duplicate writer paths.
- Add dry-run plans, expected SHA checks, divergence protection, and complete/incomplete inventory handling.

### Stage 3 — Workflow and version governance
- Add workflow dependency inventory and lockfile coverage validation.
- Add version/changelog proposals and conventional-commit fixtures.
- Keep updates, tags, releases, and publications gated and non-automatic.

### Stage 4 — Optional provider adapters
- Add provider adapters only where existing FSA contracts do not already cover the capability.
- Keep GitLab time tracking external and opt-in; complete GPL review before considering any code reuse.
- Keep notification and ranking collectors read-only and low-volume.

### Stage 5 — Independent review and rollout decision
- Run relevant unit, schema, security, dependency, and workflow tests.
- Require independent reviewer approval and all mandatory checks.
- Keep this work in draft until evidence is complete. A separate authorization is required for any live sync, scheduled writer activation, releases, billing/time-entry writes, merges, deployments, or mirror writes.

## 9. Explicit non-goals for this tranche

- No source code from the ten projects is copied or vendored.
- No third-party packages or dependencies are installed.
- No GitHub/GitLab repository, branch, issue, PR/MR, workflow, time entry, tag, or release is mutated by an assimilated runtime.
- No PAT creation, rotation, permission expansion, or secret changes.
- No workflow activation, schedule changes, dispatches, fork synchronization, mirror propagation, or production rollout.
- No claim that the ten projects are already fully integrated; this PR establishes the reviewable contract and next implementation gates.

## 10. References

- FSA Branch Synchronization Engine: `DOCS/branch-synchronization-engine.md`
- FSA workflow synchronization map: `config/workflow-sync.yml`
- FSA branch planner: `scripts/branch_sync_engine.py`
- FSA fork integrity check: `scripts/verify-fork-integrity.sh`
- FSA fork synchronization entry points: `scripts/sync-all-forks.sh`, `scripts/sync-forks.sh`, `scripts/sync-fsa-forks.sh`
