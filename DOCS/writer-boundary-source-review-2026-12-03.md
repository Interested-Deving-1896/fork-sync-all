# Revision-pinned writer-boundary source review

**Review date:** 2026-12-03  
**Reviewed source revision:** `4b850dd086a8f7215b2ae7d9ee87e855187e2738` (canonical `main`)  
**Tracking:** [#1352](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1352), [#1011](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011), [#1340](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1340)

## Scope and interpretation

This is a bounded manual source review of six high-risk writer paths previously identified in #1011. Blob SHAs pin each inspected file to the reviewed source. Line numbers refer to those exact blobs at the reviewed revision.

A finding that a path has no demonstrated call to the canonical #1011 decision is **not** proof that no other upstream or runtime control exists. Workflow source and script source establish possible execution paths, not that a workflow has run or that a credential is currently available. No live execution was performed.

Status terms used here:
- **source-confirmed writer path** — source contains a direct provider/Git mutation call or invokes a helper that does;
- **guard gap to resolve** — no final-boundary #1011 decision check is demonstrated in the reviewed path;
- **runtime unverified** — no claim about current execution, credential availability, or actual external effects.

## Findings

### 1. Codebase sync adapter: force bypasses its local dry-run branch

- `fsa-api/core/adapters/codebase/sync.sh`
- Blob: `89fe81290c6e8a1e742d2e749ab675cc13229295`
- Lines 64–90.
- The `force=true` path selects `critical-deploy-gitlab.yml`; the dry-run return is guarded by `dry_run and not force`. Therefore `force=true` reaches the workflow-dispatch POST even when `dry_run=true`.
- The source comment describes this as a direct Git push path. The final POST is in this adapter file.
- **Classification:** source-confirmed workflow-dispatch writer; high-priority guard gap. Force must not override a dry-run or canonical authorization denial.

### 2. Merge-to-monorepo: repository creation, force-capable push, and mirror dispatch

- `scripts/merge-to-monorepo.sh`
- Blob: `e1b99b56f56541364606d69acfbd3431a92d8892`
- Lines 130–150 (repository creation); 490–517 (push and optional dispatch).
- When no target URL is supplied, the script can create a repository using the GitHub API. Later it pushes the target branch and tags using `--force-with-lease`, with a fallback to `--force`. It can then dispatch `add-mirror-repo.yml`.
- Workflow: `.github/workflows/merge-to-monorepo.yml`, blob `db9b3c202af429e709bc211e46b6d4555202ac24`; lines 12–54 define dispatch inputs, and line 57 grants `contents: write`. There is no dry-run input in this workflow definition.
- **Classification:** source-confirmed repository-creation, Git-push, and workflow-dispatch paths; high-priority guard gap. A local preflight/plan-only contract and canonical gate check are not demonstrated at each final writer.

### 3. Kernel content publisher: default live mode and forced branch update

- `scripts/push-kernel-content.sh`
- Blob: `70deacfea6b96ea6124e04bfb5a5fa1aa7485831`
- Lines 20–24 set `DRY_RUN=false` unless the CLI flag is supplied; line 132 pushes `main --force`.
- Workflow: `.github/workflows/push-kernel-content.yml`, blob `452920a77b3b419bbd806de0a661300da3394862`; lines 7–17 define manual dispatch and a `dry_run` input defaulting to false; line 32 grants `contents: write`; lines 47–54 pass the input to the script.
- **Classification:** source-confirmed force-push path with live-by-default workflow input; high-priority guard gap.

### 4. Repository onboarding: event-driven entry points and multiple provider mutations

- `scripts/onboard-repo.sh`
- Blob: `7ec9ae063f806340592c194d503dc0265ad5714b`
- Line 32 defaults `DRY_RUN` to false. Lines 126–141 can dispatch mirror setup; further script sections perform label, branch-protection, topic, description, and downstream operations with local dry-run branches.
- Workflow: `.github/workflows/onboard-repo.yml`, blob `95818cc56d120f98ace2c4d9347353884e31fb9d`; lines 11–20 include `repository_dispatch`, push, and manual workflow-dispatch entry points. Lines 134–171 inject `SYNC_TOKEN` as `GH_TOKEN` and set the dry-run input default to false.
- **Classification:** source-confirmed multi-operation provider writer and dispatch path. Local dry-run checks exist, but a plan-bound #1011 decision at each final provider mutation is not demonstrated. Effective credential scope is runtime-unverified.

### 5. GitLab-to-GitHub sync: outer dry-run guard does not sit inside the helper

- `scripts/sync-from-gitlab.sh`
- Blob: `7d4e0792b137f6d9141652c2730348d4f4a7c78a`
- Lines 22 and 85 define the dry-run setting and outer-loop skip. The `sync_repo` helper contains branch pushes and a tag push (tag push at line 189) without an equivalent guard inside the helper.
- **Classification:** source-confirmed Git push path; guard is caller-dependent rather than enforced at the final helper boundary. Every caller must be traced and the helper must fail closed independently.

### 6. UAA vendor sync: reusable direct-push helper

- `scripts/push-with-rebase-retry.sh`
- Blob: `d9cb7a14b18ac85d589b1f077a7341cc30eb5d21`
- Line 49 performs `git push` after fetching/rebasing. The helper itself has no dry-run or #1011 authorization check.
- Caller workflow: `.github/workflows/sync-uaa-vendor.yml`, blob `cb1eba127471f47f0a06d3ce54fdc55ba8b6397e`; lines 23–36 enable push, schedule, and manual dispatch; lines 69–71 set `DRY_RUN`; lines 127–128 short-circuit before commit/push when dry-run is true; line 134 calls the helper after commit.
- **Classification:** source-confirmed reusable Git push helper; caller currently has a dry-run branch, but the helper does not enforce the caller's authorization or dry-run contract. All callers of this helper remain to be inventoried.

## Required next work

1. Trace every caller, workflow, reusable workflow, composite action, external action, and alternate provider route for each reviewed helper.
2. Define a versioned operation/decision envelope by reusing #1011 and existing lifecycle/evidence contracts; do not create a second authorization authority.
3. Put the same canonical decision check immediately before each final mutation, including force/fallback paths and nested helper calls.
4. Add negative tests proving zero provider calls and zero Git ref changes for denied, unknown, stale, mismatched, expired, replayed, dry-run, and unavailable-gate cases.
5. Test provider adapters in disposable sandboxes only after inventory and negative tests are reviewed; require separate exact-scope, plan-digest-bound approval and independent read-back for live E2E.
6. Expand discovery beyond the scanner's current roots/extensions to include external reusable workflows/actions, dynamic dispatch, generated code, aliases, SDKs, and other languages. Keep completeness false until independently justified.

## Coverage status

This bounded review classifies six source-level paths. It is not a complete writer inventory. No production writer was changed, no #1011 decision was integrated, no negative writer-bypass test was added, and no sandbox or live E2E was run. The overall engine remains **candidate discovery plus bounded source review**, not gate enforcement.
