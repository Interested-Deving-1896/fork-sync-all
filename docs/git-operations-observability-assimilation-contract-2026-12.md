# Git Operations & Observability Assimilation Contract

**Status:** research baseline; draft proposal  
**Target:** `Interested-Deving-1896/fork-sync-all`  
**Inventory date:** 2026-12-27  
**Related work:** PR #1746, Git Project Assimilation Contract

## 1. Objective

Assimilate reusable capabilities from the twelve listed repositories into FSA's existing engines and governance architecture. This is capability assimilation, not blind source import, dependency installation, or activation of new writers.

This tranche complements PR #1746. It should ultimately be reconciled into a unified Git-project assimilation roadmap rather than create competing fork-sync engines. The existing Branch Synchronization Engine (#983), workflow synchronization configuration, branch/fork scripts, audit/polling paths, and authorization gate remain canonical until an architecture review explicitly changes them.

## 2. Source inventory and preliminary disposition

Repository metadata and default-branch README material were inspected. All twelve account repositories are forks; the parent/upstream source must be treated as the primary provenance origin. Repository-level license metadata is preliminary, not a file-level legal determination.

| Source | Observed capability | Parent / declared license | FSA disposition |
|---|---|---|---|
| [markdown-magic-build-badge](https://github.com/Interested-Deving-1896/markdown-magic-build-badge) | Rewrites README badge templates using current branch context; supports markdown-magic transforms and Git hooks | rishichawda/markdown-magic-build-badge; MIT | Optional documentation badge renderer. Prefer FSA-generated, trusted CI status data; never run arbitrary README transforms from untrusted PRs. |
| [pam](https://github.com/Interested-Deving-1896/pam) | Shell utility to pull one branch and merge it into another | epicmet/pam; MIT | Requirements/reference only until shell implementation, branch semantics, conflict handling, and installer are reviewed. Do not execute remote `wget | bash` installer. |
| [git-list-updated](https://github.com/Interested-Deving-1896/git-list-updated) | Lists changed files between base/head refs; supports extension filters and piping to commands | medikoo/git-list-updated; ISC | Candidate read-only changed-file inventory for targeted validation. Treat filenames as untrusted data; use argument arrays, not shell interpolation. |
| [git-sync-alt](https://github.com/Interested-Deving-1896/git-sync-alt) | Updates eligible local branches across remotes; optional pruning of merged branches | arbourd/git-sync; MIT | Candidate local-repository maintenance adapter. Fast-forward-only semantics and prune deletion need explicit dry-run, allowlist, and per-branch confirmation; never run automatically in CI. |
| [github-webhook-observer-2021](https://github.com/Interested-Deving-1896/github-webhook-observer-2021) | Node service receives GitHub push webhooks and triggers project/container rebuild commands | adlnet/github-webhook-observer-2021; Apache-2.0; archived upstream | Historical event-ingestion reference only. Rebuild command execution, daemon installation, and persistent service are out of scope; any clean implementation needs signature, replay, allowlist, isolation, and approval controls. |
| [gitup](https://github.com/Interested-Deving-1896/gitup) | Fetches and fast-forwards local branches to remote tracking branches without checkout; protects dirty/current worktree and divergent branches | davestimpert/gitup; no declared license | Behavior reference only. No source copying until a valid license is established; independently specify fast-forward-only local branch refresh. |
| [git-snapshot](https://github.com/Interested-Deving-1896/git-snapshot) | Creates/updates a branch from a directory snapshot; supports tags, remote publishing, dry-run, and force option | mob-sakai/git-snapshot; MIT | Candidate artifact/subtree snapshot planner. Only dry-run/read-only planning in initial integration; branch/tag/remote publishing and force mode remain separately gated. |
| [dashgit](https://github.com/Interested-Deving-1896/dashgit) | Browser dashboard for GitHub/GitLab issues, PRs, reviews, branches, statuses, notifications, reminders, and grouped dependency updates | javiertuya/dashgit; MIT | Candidate read-only dashboard/API view or FSA reporting contract. Do not import OAuth/PAT storage model or automatic dependency-PR merging; use existing approved credential abstractions and least privilege. |
| [cobalt-spark](https://github.com/Interested-Deving-1896/cobalt-spark) | Zsh prompt with live Git state, branch shortening, dirtiness, operation state, divergence, and fswatch refresh | azhuchkov/cobalt-spark; MIT | Optional developer UX/documentation integration only; not an FSA runtime dependency. Review shell hooks and watcher lifecycle before recommending installation. |
| [repowatch](https://github.com/Interested-Deving-1896/repowatch) | Consumes Gerrit events or GitLab webhooks, updates checked-out repository branches, then runs configured commands | kincl/repowatch; Apache-2.0 | Requirements/reference only. Branch checkout and arbitrary post-update commands are privileged side effects; no automatic execution or source reuse before security review. |
| [update-git-branch-action](https://github.com/Interested-Deving-1896/update-git-branch-action) | GitHub Action updates a target branch to the action's current commit; optional force push and PAT | Embraser01/update-git-branch-action; MIT | Compare semantics with FSA writer adapter. Do not install or invoke; force push and PAT use are prohibited in this tranche. Pin exact action revisions if ever adopted. |
| [git-rebase-all](https://github.com/Interested-Deving-1896/git-rebase-all) | Rebases a tree of dependent topic branches onto a new base and forwards continue/skip/abort options | nornagon/git-rebase-all; no declared license | Requirements reference only until license and code provenance are resolved. FSA should plan dependency-aware rebases; no automatic history rewrite or conflict resolution. |

## 3. Capability mapping

| Capability | FSA integration point | Required behavior |
|---|---|---|
| Branch update and synchronization | Existing Branch Synchronization Engine (#983) and planner | Consolidate branch eligibility, fast-forward, divergence, and upstream semantics into one planner; never add a competing writer. |
| Multi-branch local refresh | Developer/local maintenance tooling | Read-only preview first; distinguish clean/dirty, ahead/behind, diverged, detached, and missing upstream states. |
| Branch merge/rebase orchestration | Branch topology and PR refresh planning | Build dependency DAG, detect cycles/ambiguous ancestry, produce ordered dry-run plans; never rewrite history without separate authorization. |
| Changed-file discovery | PR-event validation and test selection | Exact base/head SHA, complete diff, safe path normalization, deterministic output, no shell injection. |
| Directory snapshots | Layout/packaging and artifact planning | Record source tree and target refs; reproducible snapshot manifest; publishing is a separate writer action. |
| Webhook observation | PR-event containment and polling/event ingestion | Verify provider signature, delivery ID, timestamp/replay window, event type, repository identity, branch allowlist, and idempotency before enqueueing. |
| Rebuild/event actions | Existing workflow and environment governance | Treat event payload and repository content as untrusted; enqueue a constrained request, never run arbitrary command strings from webhook config. |
| Repository dashboard | Audit, polling, PR/MR status, and metrics | Read-only aggregation with freshness, pagination, rate-limit, and permission metadata. |
| Build badge generation | Documentation/status reporting | Derive badges from canonical CI/check data and exact refs; never infer success from branch name or stale status. |
| Developer Git prompt | Optional operator UX | Display-only; no role in authorization, merge readiness, or provider writes. |

These are candidate sub-capabilities of existing engines, not a mandate to create ten new top-level engines.

## 4. Common data and execution contracts

- Repository identity includes provider, host, immutable repository ID where available, owner/name, and explicit upstream identity.
- Every branch observation records full ref, observed SHA, upstream ref/SHA, dirty/worktree state when local, timestamp, provider, and completeness.
- Every plan pins exact base/head/source SHAs and declares its intended side effects.
- Diff/file inventory records must preserve paths as data, reject traversal/control characters where applicable, and never interpolate filenames into shell commands.
- Branch update plans classify fast-forward, already-current, behind, ahead, diverged, missing upstream, protected, and unknown states.
- Rebase plans require a validated branch dependency graph, topological ordering, cycle detection, and explicit conflict stops.
- Snapshot manifests identify prefix/path, source commit/tree, destination ref, content digest, and whether history is retained or squashed.
- Webhook envelopes include provider delivery ID, event type, repository identity, ref, commit SHA, event timestamp, signature-verification result, replay status, and normalized payload digest.
- Event handlers are idempotent and enqueue bounded work. They do not execute arbitrary commands or trust branch-controlled scripts.
- Dashboard and badge data retain source timestamps, check-run identifiers, exact commit SHAs, and permission/rate-limit context.
- All writer adapters re-read current refs immediately before mutation, validate expected SHAs and #1011 authorization, then read back and verify results.

## 5. Security and authorization requirements

- Preserve Global Authorization Gate #1011 default-deny semantics.
- No force pushes, forced branch updates, branch deletion/pruning, merges, rebases, tag creation, remote publishing, workflow activation, rebuilds, deployments, or mirror propagation in this tranche.
- A fast-forward-only operation is still a repository mutation and must pass the same authorization gate.
- Webhook secrets must be stored only in approved secret storage; never in query strings, command-line arguments, logs, fixtures, or checked-in environment files.
- Verify webhook HMAC/signature using constant-time comparison, reject stale/replayed delivery IDs, enforce event/repository/ref allowlists, and rate-limit.
- Never run a webhook-provided command, branch script, workflow, container rebuild, package lifecycle hook, or repository-controlled executable as a privileged service.
- Separate event intake from execution. Use a constrained queue and sandboxed worker with fixed operation identifiers and typed parameters, not shell command strings.
- Do not use broad classic PAT scopes or store OAuth/PAT credentials in localStorage. Use existing approved credential abstractions and least privilege.
- Treat dashboard data, branch names, file paths, commit messages, README content, and repository-controlled workflow definitions as untrusted.
- Disable or reject force options even if an upstream tool exposes them. No automatic conflict resolution or destructive cleanup.
- Third-party GitHub Actions must be pinned to immutable commit SHAs, have reviewed permissions, and run only in appropriately isolated workflows.
- Preserve audit evidence: actor/authorization, request/delivery ID, input SHA, planned operation, decision, output SHA, and verification status without exposing secrets.

## 6. Licensing and provenance gates

- Repository metadata indicates MIT for markdown-magic-build-badge, pam, git-sync-alt, git-snapshot, dashgit, cobalt-spark, and update-git-branch-action; ISC for git-list-updated; Apache-2.0 for github-webhook-observer-2021 and repowatch.
- gitup and git-rebase-all have no declared repository license metadata in the inspected repositories. Do not copy their source unless a valid license grant is established.
- The repositories are forks. Verify parent license, exact revision, file-level headers, bundled assets, dependencies, generated artifacts, and modifications before reuse.
- The archived status of github-webhook-observer-2021 is a maintenance/security concern independent of its Apache-2.0 metadata.
- Do not copy a README's remote-install pipe-to-shell instructions into FSA automation.
- No source code, packages, action dependencies, shell hooks, or runtime services are copied or installed in this documentation tranche.

## 7. Staged implementation

### Stage 0 — Contract and source map
- Record all twelve repositories, parent provenance, observed function, license metadata, and preliminary disposition.
- Map each capability to existing FSA engines to avoid duplicate writers.
- Define explicit non-goals and security requirements.

### Stage 1 — Read-only fixtures and contracts
- Add versioned schemas for branch observations, branch update plans, rebase dependency graphs, snapshot manifests, changed-file inventories, and webhook envelopes.
- Add fixture tests for clean/dirty trees, fast-forward, ahead/diverged, missing upstream, protected refs, branch dependency cycles, rename/deletion paths, traversal-like filenames, incomplete diffs, webhook signature failure, replay, duplicate delivery, stale timestamp, and disallowed refs.
- Keep tests offline and deterministic.

### Stage 2 — Planner consolidation
- Integrate local refresh, multi-branch updates, and rebase topology as planner modes under the existing synchronization architecture.
- Ensure one canonical classification/policy path and one separately gated writer boundary.
- Emit dry-run plans with expected SHA leases and explicit stop reasons.

### Stage 3 — Event and dashboard contracts
- Add a normalized, verified webhook intake contract that only queues typed, allowlisted work.
- Add read-only GitHub/GitLab dashboard aggregation using existing provider adapters and least-privilege scopes.
- Add canonical CI badge/status generation tied to exact commit SHAs.

### Stage 4 — Optional developer UX and snapshots
- Evaluate branch-aware badge rendering, local prompt status, and deterministic directory snapshots as optional tools.
- Keep local UX independent of FSA server/runtime dependencies.
- Publishing snapshot branches/tags or installing shell hooks requires separate approval.

### Stage 5 — Review and controlled rollout
- Run schema, fixture, unit, security, dependency, and PR-event containment tests.
- Obtain independent architecture, security, and licensing review.
- Keep changes draft until review and mandatory checks pass.
- Any live writer activation, webhook service deployment, rebuild, force operation, branch deletion, merge/rebase, tag/release, or mirror action requires separate explicit authorization.

## 8. Explicit non-goals

- No source import, vendoring, package installation, or shell-hook installation.
- No webhook listener deployment or webhook registration.
- No rebuild, container, or deployment command execution.
- No branch update, prune, merge, rebase, force push, tag, snapshot publication, or remote write.
- No OAuth/PAT creation, rotation, scope expansion, or credential storage changes.
- No automatic dependency-PR merging, notifications, billing, or production rollout.
- No claim that these repositories are already runtime-integrated.

## 9. Source references

- FSA Branch Synchronization Engine: `DOCS/branch-synchronization-engine.md`
- FSA branch planner: `scripts/branch_sync_engine.py`
- FSA workflow synchronization: `config/workflow-sync.yml`
- Related earlier assimilation baseline: PR #1746, `docs/git-project-assimilation-contract-2026-12.md`

## 10. Implementation progress — read-only Stage 1

The initial fixture-backed implementation now exists on the assimilation branch:

- `scripts/git_observation.py` validates provider-neutral branch observations, normalizes revision-pinned changed-file inventories, and validates already-verified webhook envelopes. It has no provider client, Git subprocess, filesystem mutation, listener, signature secret, or writer.
- `schemas/branch-observation.schema.json` defines stable repository/ref/SHA identity, optional upstream identity, worktree state, relationship classification, and observation time.
- `schemas/changed-file-inventory.schema.json` defines exact base/head SHAs, completeness, and typed file-change entries.
- `schemas/verified-webhook-envelope.schema.json` requires a positive signature-verification result, non-replayed delivery, allowlisted repository/ref, delivery identity, commit SHA, and payload digest; it validates evidence after ingress and does not implement webhook authentication.
- `tests/test_git_observation.py` covers normalized read-only output, dirty/diverged/no-upstream states, exact SHA validation, incomplete inventories, deterministic ordering, rename pairs, duplicate paths, traversal/absolute/backslash/control-character paths, malformed input types, and webhook signature/replay/allowlist/digest rejection.

The branch observation contract is evidence-only: it does not infer that a branch is safe to update. The changed-file contract treats incomplete inventories as incomplete and rejects unsafe path forms before any downstream test-selection logic. These contracts are intentionally adjacent to, not a replacement for, `scripts/branch_sync_engine.py` and its existing PR refresh planner.

Validation still requires the repository's CI to execute the new test module and independent review. No provider reads/writes, webhook listener, branch update, merge, rebase, force push, pruning, workflow dispatch, mirror propagation, or deployment was performed.
