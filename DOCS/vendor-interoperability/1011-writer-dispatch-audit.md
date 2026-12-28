# FSA #1011 writer and dispatch-path audit (initial source inventory)

**Status:** offline static source audit; incomplete inventory; no runtime/provider verification.
**Baseline:** `main` as read during this audit on 2026-12-28.
**Purpose:** identify concrete mutation/dispatch boundaries that must consume the single FSA #1011 decision before any live activation.

This document records observations, not authorization to execute. It does not certify every workflow, route, script, repository, or provider adapter. The scan was targeted at shared FSA API adapters, representative dispatch scripts, the canonical vendor operation schema, and the full-chain/mirror workflows.

## Executive result

The reviewed code contains multiple direct dispatch and mutation paths. In the reviewed paths, I did not find a call to a shared #1011 decision verifier immediately before the provider mutation. The common `fsa_api_post` / `fsa_api_patch` / `fsa_api_delete` helpers shown in `fsa-api/core/lib/fsa-adapter.sh` perform authenticated HTTP requests but do not themselves enforce an operation-bound #1011 decision. Authentication, quota checks, workflow allowlists, feature toggles, and dry-run flags are not substitutes for authorization.

**Disposition: BLOCK live activation of the reviewed mutation paths until the shared #1011 enforcement boundary is implemented and independently verified.** This is a source-level blocker finding, not proof that every path in the repository is unprotected.

## Evidence inventory

| Path | Observed behavior | #1011 status in reviewed source | Required treatment |
|---|---|---|---|
| `fsa-api/core/lib/fsa-adapter.sh` | Shared GitHub REST POST/PATCH/DELETE helpers; platform initialization and token selection | Helpers issue authenticated mutations; no decision-verification hook is present in the reviewed helper implementation | Make every mutation helper require a verified, operation-bound decision; reject missing, expired, mismatched, replayed, or unverifiable decisions |
| `fsa-api/core/adapters/workflows/run.sh` | Dispatches GitHub Actions; GitLab pipeline trigger via API POST; Gitea/Forgejo/Codeberg workflow dispatch | Direct provider-specific dispatch branches; workflow resolution/toggle/quota checks do not prove #1011 approval | Gate immediately before each provider POST; bind host/project/repository/ref/workflow/inputs/actor/plan digest |
| `fsa-api/core/adapters/docs/dispatch.sh` | Resolves docs workflow, checks an allowlist and quota, then dispatches GitHub Actions | Allowlist and quota checks only; no #1011 decision verification in the reviewed body | Keep allowlist as defense in depth; require same global decision at dispatch boundary |
| `fsa-api/core/adapters/chain/flush.sh` | Dispatches `full-chain-flush.yml` | Quota check followed by direct dispatch in reviewed excerpt; full-chain workflow is highly privileged | Treat as high-risk protected dispatch; exact workflow/ref/inputs and all child-stage scope must be authorized; no ambient/transitive child grants |
| `scripts/dispatch-and-wait.sh` | Dispatches child workflows, adopts recent runs, polls/cancels on timeout, supports retries/capacity admission | Operational idempotency and queue controls are not authorization; reviewed entry path does not establish a #1011 decision | Authorize each exact child dispatch; preserve parent/child operation identity without widening scope; separately authorize cancellation if policy requires |
| `scripts/rerun-after-rate-limit.sh` | Re-dispatches workflow with declared defaults plus retry marker after quota recovery | Retry loop guard and DRY_RUN are not #1011 authorization | Retry must revalidate fresh authorization and exact operation identity; default-deny if expired or changed |
| `scripts/mirror-to-osp.sh`, `scripts/sync-all-forks.sh` | Provider ref/repository synchronization; force/dry-run controls | Writer-capable paths; a boolean dry-run input is not an authorization decision | Bind source/destination host, repo, refs, expected object IDs, direction, force policy, and plan digest; verify read-back |
| `scripts/onboard-repo.sh` | Repository labels, branch protection, topics, downstream setup and workflow dispatch | Contains repository-setting and provider mutation paths; dry-run guards are local controls only | Separate operation-bound authorization for each settings/write class and each downstream dispatch |
| `.github/workflows/full-chain-flush.yml` | Scheduled and manual protected DAG; includes mirror chain and GitLab stages; declares `actions: write` | Workflow trigger/permissions and rehearsal/plan modes do not establish an FSA #1011 decision at every child writer | Enforce at parent dispatch and independently at each child/provider writer; live mode remains blocked absent verified decision |
| `.github/workflows/mirror-to-osp.yml` | Scheduled/manual mirror with dry-run and force inputs | Schedule/manual trigger and dry-run/force inputs are not authorization | Gate immediately before actual ref writes and bind exact refs/object IDs/direction |

The above paths were read from the repository's `main` branch. Examples of directly reviewed code include:

- `fsa-api/core/adapters/workflows/run.sh`: GitLab pipeline creation uses an HTTP POST; GitHub and Gitea-compatible branches dispatch workflows.
- `fsa-api/core/adapters/docs/dispatch.sh`: after workflow allowlist and quota checks, calls `fsa_api_post` on the workflow dispatch endpoint.
- `fsa-api/core/adapters/chain/flush.sh`: after quota check, calls `fsa_api_post` on `full-chain-flush.yml`.
- `fsa-api/core/lib/fsa-adapter.sh`: common authenticated HTTP mutation helpers are transport helpers, not policy verifiers.
- `schema/vendor-operation.schema.json`: canonical vendor-operation contract is deliberately plan-only (`dry_run: true`, planning actions); it is not an authorization decision and must not be treated as one.

## Cross-platform findings

1. FSA has provider-specific branches for GitHub, GitLab, Gitea, Forgejo, and Codeberg. A single provider-neutral decision must be evaluated by every branch; platform token permissions remain defense in depth.
2. The reviewed GitLab dispatch branch constructs and sends a pipeline-creation POST. This audit did not contact GitLab, inspect live credentials, or invoke that branch.
3. A shared authorization decision cannot be inferred from workflow name, repository membership, token presence, quota availability, a feature toggle, an allowlist, a `dry_run` flag, or a parent workflow's authorization.
4. The decision must be rechecked at the last responsible writer boundary, after resolving the actual target and before sending the mutation request.
5. The postcondition must be independently read back and compared with the authorized expected result. Ambiguous/partial completion must stop and surface a reconciliation blocker rather than retrying with broadened scope.

## Required implementation sequence

1. Reconcile the merged MPEF contract/schema with FSA's canonical `schema/vendor-operation.schema.json` and existing #1011 authority. Do not create a second operation, policy, provider, credential, workflow, or evidence registry.
2. Define the trusted issuer/key-verification mechanism and policy-version trust root. A schema-valid JSON object or an unsigned issuer string is not proof of authorization. Until cryptographic authenticity and revocation/expiry semantics are established, all privileged mutations must fail closed.
3. Introduce the shared decision-verification interface at the existing #1011 boundary and call it at every writer/dispatch boundary. No adapter may provide a bypass flag or accept ambient authority.
4. Expand the inventory to all API routes, shell/Python scripts, SDK/CLI paths, workflow triggers, schedules, webhook handlers, retry/recovery jobs, child processes, provider writes, repository settings, credentials, releases, artifacts, deployments, and local execution.
5. Add negative/adversarial tests: missing decision; deny decision; wrong actor/provider/host/repository/ref/direction/action; changed inputs/plan digest; expired/revoked decision; replay; stale expected object IDs; dry-run/live mismatch; child dispatch scope escalation; provider adapter bypass; partial/ambiguous write.
6. Run exact-head offline tests and normal PR-event CI. Obtain independent security review. Only then consider separately authorized, read-only provider verification. Live writer activation, mirror propagation, merges, credentials/settings, releases, and deployments remain separately gated.

## Repository snapshot and audit limitations

At the audited base commit `169bd0c5d390988ffe54bc022d400dc6b6eebaf0`, a recursive Git tree read returned `truncated=false` with 2,265 tree entries. It contained 201 workflow YAML files under `.github/workflows/`, 334 shell/Python/JavaScript/TypeScript files under `scripts/` and `fsa-api/`, and 156 files under `DOCS/` or `docs/`. These are inventory counts only; they do not mean those files have all been inspected or that every workflow is executable.

- This is a targeted initial source inventory, not a complete repository-wide call graph.
- GitHub code search is not exhaustive and can be limited by indexing/default-branch coverage.
- No workflows were dispatched, no scripts were executed, no GitLab endpoint was contacted, no credential was read, and no provider mutation was attempted.
- No claim is made that all 6,409 FSA-related repositories or every workflow/route has been audited.
- No authorization verifier or trusted issuer implementation is claimed to exist as a result of this audit.

## Gate decision

**Current disposition: DENY / BLOCK for live mutation and privileged dispatch on the reviewed paths until the shared #1011 verifier, trusted issuer validation, writer-boundary interception, negative tests, exact-head CI, and independent review are complete.** Offline source review and documentation may continue within their authorized scope.
