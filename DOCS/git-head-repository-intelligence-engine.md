# Git Head & Repository Intelligence Engine

**Status:** architecture proposal and source-repository inventory; not an operational engine implementation.

## Decision

Create one provider-neutral **Git Head & Repository Intelligence Engine** (GHRI). “Head” is retained in the name because Git's `HEAD` is a precise reference concept, but the engine's remit is broader than reading the `.git/HEAD` file.

The engine owns read-oriented inspection and evidence about repository identity, current checkout state, refs, branch relationships, commit ancestry, reflogs, repository discovery, and recoverability. It coordinates with existing specialist engines rather than replacing them.

It must not silently become a second Commit, Branch, PR, Fork/Sync, GitFS, or Gated Upstream–Downstream Flow engine.

## Scope and capabilities

1. **HEAD and checkout inspection** — symbolic or detached HEAD, unborn branch, worktree context, git directory/common directory, and safe handling of linked worktrees.
2. **Reference inventory** — local and remote branches, tags, symbolic refs, packed refs, upstream/tracking relationships, and ref freshness.
3. **History and divergence intelligence** — commit IDs, ancestry, ahead/behind counts, merge bases, shallow/partial-clone limitations, and explicit unknown states.
4. **Repository discovery** — enumerate repositories within an explicitly scoped directory or authorized forge account; preserve pagination and completeness evidence.
5. **Status and operator visibility** — staged, unstaged, untracked, conflicted, stashed, in-progress operation, and concise status summaries for dashboards/CLI.
6. **Backup and recovery assessment** — identify backup coverage and candidate recoverable objects/index state; recovery is a separately planned operation with destination isolation and verification.
7. **Reference integrity and provenance** — record observation time, source endpoint, repository identity, ref/object format, commit IDs, tool version, permissions, and evidence completeness.
8. **Security posture inspection** — detect accidentally exposed Git metadata without downloading or reconstructing source contents.

## Explicit boundaries

| Concern | Owning engine / boundary |
|---|---|
| Creating commits, autosquash, commit messages, or pushing | Commit Engine |
| Creating, renaming, deleting, or switching branches | Branch Engine |
| Pull request creation, review, merge and lifecycle | PR Engine |
| Cross-repository direction, authority and gated propagation | Gated Upstream–Downstream Flow Engine |
| Mounting Git repositories as filesystems | GitFS Engine |
| Forge API transport and provider-specific pagination | GitHub/GitLab/other provider adapters |
| CI/CD pipeline execution and scheduling | Workflow/Fleet engines |
| Restoring refs, index or objects | Recovery workflow, requiring an explicit plan and authorization |

The GHRI may produce recommendations and machine-readable evidence for these engines. It does not gain mutation authority from detecting a newer commit, a missing ref, or a recoverable object.

## Shared observation contract

Every observation should carry:

- schema version and observation ID;
- provider and stable repository identity, plus canonical URL where available;
- local path/worktree identity when applicable (avoid leaking sensitive absolute paths into shared logs);
- observed HEAD kind: symbolic, detached, unborn, missing, or unknown;
- branch/ref names and object IDs without assuming SHA-1 (support SHA-256 repositories);
- upstream and remote identities, with credentials and secret-bearing URL components redacted;
- observed commit and merge-base evidence, ahead/behind counts, and limitations;
- dirty/index/conflict/operation state;
- timestamp, tool/runtime version, permissions, and source provenance;
- completeness state: complete, partial, stale, inaccessible, unsupported, or unknown.

Unknown, stale, partial, inaccessible, and unsupported must remain distinct from “clean”, “no refs”, or “no recovery candidates”.

## Safety and mutation gates

- Default operation is read-only. Discovery scope must be explicit; no unbounded filesystem or account crawl.
- Never execute `reset --hard`, `clean`, checkout/switch, rebase, cherry-pick, commit, push, ref deletion, or force update as a side effect of observation.
- No automatic pull/reset policy. In particular, tools that reset a checkout before pulling must not be wired into a generic “sync all” action.
- Recovery is copy-out first: preserve the original repository, write candidates to a separate recovery area, record hashes, and verify before proposing any restore.
- A proposed ref restoration or index restoration requires an exact before/after plan, expected current state (lease), authorization, backup, and post-operation verification.
- Do not expose tokens, credential-bearing remote URLs, private paths, or recovered source in logs or telemetry.
- Security checks must not retrieve exposed source trees, Git objects, configuration secrets, or credentials. Report the exposure and remediation evidence only.
- Fail closed on incomplete pagination, ambiguous repository identity, shallow history, unsupported object formats, missing permissions, or inconsistent ref snapshots.
- Dry-run dominates force; force must never bypass authorization, ownership, or expected-state checks.

## Inventory of supplied repositories

The following repositories were confirmed to exist under the supplied GitHub owner during this review. README inspection was available for most, but some repositories had no root `README.md`; those are marked for follow-up rather than assigned an invented purpose.

| Repository | Observed role from available README | Proposed relationship |
|---|---|---|
| [HeaderPuller](https://github.com/Interested-Deving-1896/HeaderPuller) | Root README unavailable in this review; purpose unverified | Hold for source/license/entrypoint inspection |
| [headroom](https://github.com/Interested-Deving-1896/headroom) | AI-agent context compression/token reduction project; not Git HEAD management | Optional AI context-budget integration only after provenance/license and behavior review |
| [git-extras](https://github.com/Interested-Deving-1896/git-extras) | Root README unavailable in this review; purpose unverified | Hold for source/license/entrypoint inspection |
| [QuickLook.Plugin.GitFolderViewer](https://github.com/Interested-Deving-1896/QuickLook.Plugin.GitFolderViewer) | Windows QuickLook plugin displaying Git folder metadata: branch/detached HEAD, remote, HEAD commit, branch count and recent reflog | Read-only desktop presentation adapter |
| [GitAutoCommit](https://github.com/Interested-Deving-1896/GitAutoCommit) | .NET watcher that periodically commits to a development branch and can squash/merge; optional push | Do not embed its autonomous write behavior; extract only ideas for opt-in checkpoint proposals, routed through Commit Engine |
| [gitline](https://github.com/Interested-Deving-1896/gitline) | Shell-prompt Git status HUD, including branch, local/remote commits, staged/unstaged/untracked/unmerged and stashes | CLI/status presentation adapter; README indicates legacy Python 2.6+ requirement, so modernize/replace rather than assume runtime compatibility |
| [git-sync](https://github.com/Interested-Deving-1896/git-sync) | Folder tool that performs `git reset --hard HEAD` then pull on direct child repositories | High-risk sync adapter; exclude from automatic execution and use only as a source for hazard tests/policy checks |
| [git-heads](https://github.com/Interested-Deving-1896/git-heads) | Summarizes local and corresponding remote branch HEAD hashes across multiple remotes | Strong read-only reference/divergence inventory input |
| [list-repos](https://github.com/Interested-Deving-1896/list-repos) | Lists active branches for repositories in a specified directory, with filters and attention view | Local repository discovery/status adapter |
| [gitbook-plugin-canonical-link](https://github.com/Interested-Deving-1896/gitbook-plugin-canonical-link) | Adds canonical HTML link metadata to GitBook pages | Documentation publishing concern; not part of Git HEAD engine |
| [Lets-Git-Started](https://github.com/Interested-Deving-1896/Lets-Git-Started) | Beginner Git/GitHub workshop and contribution guide | Onboarding/training material, not runtime engine code |
| [git-branch-backup](https://github.com/Interested-Deving-1896/git-branch-backup) | Root README unavailable in this review; name suggests branch backup but implementation unverified | Candidate recovery/backup adapter only after source inspection |
| [git-head](https://github.com/Interested-Deving-1896/git-head) | Small Node module that reads a Git HEAD hash from a Git directory | Narrow HEAD-inspection library; validate worktree, symbolic ref and object-format behavior before reuse |
| [Git_Slayer](https://github.com/Interested-Deving-1896/Git_Slayer) | Tool that reconstructs source from exposed `.git` directories by fetching known metadata/object paths | Do not integrate its source-retrieval behavior. At most derive a defensive, non-invasive exposure check that reports risk without downloading content |
| [Github-User-Analyser](https://github.com/Interested-Deving-1896/Github-User-Analyser) | Full-stack GitHub user/repository analytics dashboard with public profile, activity and repository metrics | Separate GitHub identity/analytics integration; not a local HEAD or ref authority |
| [git-recover-index](https://github.com/Interested-Deving-1896/git-recover-index) | Attempts recovery of staged/index content after destructive reset, writing recovered files to a separate directory | Recovery candidate adapter; isolate output, preserve originals, validate license and test on disposable fixtures |
| [git-reparent](https://github.com/Interested-Deving-1896/git-reparent) | Root README unavailable in this review; purpose and mutation semantics unverified | Hold for source/license/entrypoint inspection; do not infer safe parent rewriting |
| [concourse](https://github.com/Interested-Deving-1896/concourse) | Concourse CI/CD automation system in Go, declarative pipelines and stateless workers | Workflow/Fleet integration only; not a Git HEAD engine component |
| [Medusa](https://github.com/Interested-Deving-1896/Medusa) | LLM inference acceleration using multiple decoding heads/speculative decoding | AI runtime/model-serving integration only; unrelated to Git refs despite “heads” terminology |
| [git-radar](https://github.com/Interested-Deving-1896/git-radar) | Shell-prompt Git status HUD for file changes, local/remote commits and stashes; optional auto-fetch | Read-only status adapter; disable auto-fetch in inspection-only contexts |

### Inventory limitations

Repository metadata and selected root README files were inspected. This was not a full code, license, dependency, security, release, or upstream-divergence audit. Missing README files do not establish that a repository is empty. Before code reuse, inspect each candidate's actual source, license, origin/upstream, default branch, recent activity, tests, dependency health, and platform constraints. Several repositories appear to be imported projects; do not assume ownership of upstream intellectual property or treat the fork as an endorsement.

## Integration architecture

- **Origins/provenance** provides authoritative project and upstream identity records.
- **Repository discovery** produces scoped repository identities and completeness-aware inventories.
- **GHRI** observes HEAD, refs, history, status, divergence, and recoverability.
- **Branch and Commit engines** consume proposals only after policy and authorization.
- **Gated Upstream–Downstream Flow** decides whether a ref relationship may be proposed for propagation; GHRI does not decide source-of-truth.
- **GitFS** may consume immutable commit IDs/snapshots from GHRI.
- **Fleet/Full Pipeline** schedules observations and passes versioned evidence between engines; it cannot bypass domain gates.
- **Operator surfaces** render the same normalized read model for CLI, dashboard, accessibility, and audit evidence.

## Delivery sequence

1. **Inventory and provenance:** complete source/license/upstream/runtime audit for all 19 repositories; classify active, archived, duplicate, incompatible, or documentation-only.
2. **Read-only core:** implement a provider-neutral observation schema and local Git adapter; test symbolic/detached/unborn HEAD, linked worktrees, packed refs, multiple remotes, SHA-1/SHA-256, shallow clones, and in-progress operations.
3. **Forge discovery:** add GitHub/GitLab adapters with bounded pagination, stable IDs, explicit scope, rate-limit handling, and completeness states.
4. **Divergence and status:** implement ancestry/merge-base analysis and operator-facing status output; never infer authority from timestamps or ahead/behind counts.
5. **Recovery assessment:** add offline fixture-based recovery adapters; no in-place mutation by default.
6. **Gated mutation proposals:** integrate optional branch/ref/index restoration proposals with Commit/Branch/GUF engines and exact-state authorization.
7. **Workflow and UI integration:** wire into Fleet/Full Pipeline and operator surfaces after core contracts and tests are stable.

## Acceptance criteria

- All observations are deterministic for a fixed repository snapshot and include schema version, provenance, and completeness.
- Read-only mode demonstrably performs no writes to the worktree, refs, index, remotes, or provider.
- Tests cover symbolic/detached/unborn HEAD, worktrees, packed refs, multiple remotes, SHA-256, shallow/partial history, corruption, and interrupted Git operations.
- Incomplete or ambiguous observations never become a clean/healthy result.
- Recovery tests use disposable fixtures and prove original data remains unchanged.
- No autonomous reset/pull, commit, push, ref rewrite, merge, or exposed-source retrieval is enabled.
- Cross-engine actions are auditable, idempotent where applicable, and require explicit authorization at the owning engine boundary.

## Current implementation status

This document establishes the proposed boundary and records an initial inventory. It does **not** implement the engine, connect the listed tools, run recovery, scan arbitrary remote hosts, dispatch workflows, or authorize repository/ref mutations. The first implementation should be a read-only core and test suite, not an automatic synchronization or recovery workflow.
