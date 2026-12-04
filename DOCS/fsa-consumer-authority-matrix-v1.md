# FSA Consumer / Authority Reconciliation Matrix v1

## Status

This is a preliminary, source-backed reconciliation worksheet. It is not a complete
repository inventory and does not certify runtime reachability. The repository-wide
scanner in `scripts/fsa_mode_consumer_audit.py` provides discovery evidence; every
row still requires manual caller tracing before migration.

## Confirmed entrypoints and initial ownership

| Consumer / entrypoint | Current responsibility or evidence | Authority owner | Side-effect / risk | Migration status |
|---|---|---|---|---|
| `scripts/includes/fsa-mode.sh` | Managed/autonomous classification via repo variable and GitHub API heuristics | #1306 for future classification contract; #1011 for protected authorization | Classification controls whether local fallback workflows run; unsafe unknown-to-autonomous fallback observed | **Hold**; inventory callers and design tri-state compatibility first |
| `scripts/includes/fsa-node-identity.sh` | Source/mirror/downstream-fork role and capability predicates | #1306 for role evidence; #1168 for engine identity; #1011 for protected operations | Role predicates influence mirror and repository-write behavior | **Hold**; trace every predicate caller and operation scope |
| `fsa-api/core/adapters/codebase/sync.sh` | Direct mode-helper integration identified by initial inventory | #1149 provider adapter boundary; #1237 operation identity/proof; #1011 authorization | Potential provider writes; exact targets and guard path need caller audit | **Unverified**; trace call graph and gate |
| `scripts/reconcile-identity-assets.sh` | Direct mode/identity consumer identified by initial inventory | #1306 / #1237 / #1011 according to operation | Repository identity asset changes may be writes | **Unverified**; classify side effects and target scope |
| `.github/workflows/*` mode consumers | Initial inventory identifies managed-mode consumers including create-readmes, cleanup-branches, lts-readmes, update-infra-deps, rebase-prs, verify-fork-integrity, resolve-failures, update-readmes, check-accessibility, sync-registry-sources, translate-readmes, sync-forks, queue-manager, quota-reserve, quota-monitor, rate-limit-rerun, runner-status and notify-poller | #1175 bindings; #1136 dispatch; #1011 authorization; #1306 classification | Varies by job; workflow conditions are not authorization | **Unverified per workflow/job**; map exact steps and targets |
| `.github/workflows/mirror-to-osp.yml`, `mirror-osp-to-gitlab.yml`, `mirror-chain-dispatch.yml` | Node-role / mirror workflow consumers | #1175, #1136, #1237, #1011 | Cross-repository/provider propagation | **Hold** pending source/mirror identity and exact-target proof |
| `.gitlab-ci.yml` and `.gitlab/*` | GitLab CI and include consumers | #1149, #1175, #1237, #1011, #1306 | Provider-side jobs may dispatch or mutate | **Unverified**; resolve local/remote/project/component includes |
| `AGENTS.md`, `config/*`, `tests/*`, generated docs | Documentation, configuration and test references; not automatically runtime consumers | Owning contract/engine plus #1306 | Usually no direct production side effect; may shape generated consumer behavior | **Classify separately**; do not count documentation hits as executable consumers |

## Required fields before any consumer migration

For each concrete workflow job, script function, adapter entrypoint or reusable
workflow, record:

1. Stable consumer ID and exact repository path / entrypoint / caller chain.
2. Contract name and version; source of mode, role and provider evidence.
3. Operation and capability, exact repository/ref/resource target and scope.
4. Policy owner and the applicable #1168 engine / #1175 binding.
5. Dispatch path through #1136, if any.
6. Authorization check through #1011, including the exact mutation boundary.
7. Side-effect class: read-only, local-only, provider-read, provider-write,
   cross-repository write, dispatch, release or deployment.
8. Current unknown/error fallback, expected tri-state behavior, and reason codes.
9. Evidence freshness/provenance, test fixture, migration status and rollback.
10. Whether the reference is static, expression-derived, generated, remote or
    otherwise unresolved.

## Critical finding: do not migrate the shell helper in isolation

The current `fsa-mode.sh` returns the autonomous result when `GH_TOKEN` is
missing. Its API helper returns an empty body for non-2xx responses and transport
errors, and the caller treats an empty lookup result as no managed FSA found.
Thus missing credentials, denied access, rate limits, network failures and a
genuine not-found result can collapse into the same autonomous branch.

The current `fsa-node-identity.sh` then has a downstream-fork default when
managed-mode evidence is not established. Since node-role predicates influence
mirror and write workflows, this is a potentially high-impact ambiguity.

No runtime changes are included here. The safe next step is to add explicit
unknown/hold semantics in the shared contract and offline compatibility tests,
then migrate each consumer only after its caller chain and rollback behavior
are known.

## Manual helper review: confirmed fallback and capability semantics

The helper sources were inspected directly. These observations are source-level
facts; they are not a runtime trace of every workflow caller.

### Managed-mode helper

- An explicit `FSA_MANAGED=true` returns managed immediately.
- If `GH_TOKEN` is absent, the helper returns false and logs that it is
  assuming autonomous mode.
- `_fsa_get` emits a response body only for HTTP 2xx; non-2xx responses and
  transport failures both collapse to an empty result.
- The repository lookup treats any non-empty 2xx body as proof that the
  repository exists, without validating the response shape or repository
  identity.
- An empty result from the repository lookup proceeds to the token-owner
  lookup; if that also produces no owner/repository, the helper returns
  autonomous. A genuine 404 is therefore indistinguishable from several
  unavailable/denied/error cases at the decision boundary.
- The token-owner JSON parsing failure is suppressed and converted to an
  empty owner, also feeding the autonomous result.

**Risk:** autonomous is inferred from absence of positive managed evidence,
rather than established by affirmative, fresh evidence. This is not safe for
operations whose scope differs between managed and autonomous consumers.

### Node identity and capability predicates

The current helper's decision order is: explicit `FSA_CHAIN_POSITION`,
canonical repository slug, explicit `FSA_UPSTREAM_OWNER`, managed-mode
evidence plus non-canonical owner, then default `downstream-fork`.

The capability functions currently return true for both `source` and
`mirror` and `downstream-fork` for:
- `fsa_can_mirror_to_github`
- `fsa_can_mirror_to_gitlab`

They return true for `source` and `downstream-fork`, but false for
`mirror`, for:
- `fsa_can_update_readmes`
- `fsa_can_inject_badges`
- `fsa_can_sync_forks`
- `fsa_can_translate`
- `fsa_can_manage_templates`

The explicit role override accepts the supplied value without validating it
against the documented role set. Unknown role values fall through capability
switches to false, but are still exported as the detected position. The
function's successful return from `fsa_node_detect` must not be interpreted
as proof that the role is recognized or that any operation is authorized.

### Required per-caller reconciliation

For every workflow/function invoking these helpers or predicates, record:
- exact function/predicate and invocation path;
- workflow trigger, job-level `if`, environment and supplied variables;
- exact target owner/group/repository/ref/resource and computed scope;
- credentials and provider adapter used by the operation;
- whether the downstream operation is read-only, dispatching or mutating;
- whether #1136 owns dispatch and #1011 authorizes the actual mutation;
- safe behavior for missing token, 401/403/404/429/5xx, transport failure,
  malformed JSON, unknown role, stale evidence and conflicting evidence.

No helper or capability behavior is changed by this audit. The existing
fallbacks remain **hold for migration** until every caller is reconciled and a
compatibility/rollback plan is tested.

## Additional direct consumers found during caller tracing

### `fsa-api/core/adapters/codebase/sync.sh`

This adapter does not call `fsa_node_detect`. It implements a second role
classifier directly from `FSA_CHAIN_POSITION`, `GITHUB_REPOSITORY` and
`FSA_UPSTREAM_OWNER`, with an unconditional `downstream-fork` fallback.
For mirror/downstream roles it constructs a direct GitHub
`workflow_dispatch` HTTP POST using Python `urllib.request`; the force path
selects `critical-deploy-gitlab.yml`. The source role is a no-op.

The adapter sources `fsa-api/core/lib/fsa-adapter.sh`, which supplies platform,
quota and HTTP helpers, but the inspected `sync.sh` dispatch path itself does
not route the dispatch request through #1136. The surrounding API server's
authentication/authorization middleware and the complete route registration
were not proven by this source inspection; therefore this is a confirmed
**dispatch-authority integration gap candidate**, not a claim that the endpoint
is unauthenticated.

Required action before migration: trace route registration and middleware,
establish exact operation/target binding, replace duplicated role inference
with the canonical #1306 evidence result, and route any protected dispatch
through #1136 with #1011 authorization at the mutation boundary. Do not
activate this path or alter its runtime behavior as part of this audit.

## Confirmed node-identity workflow consumers

Static source search identifies the following direct workflow consumers of
`fsa-node-identity.sh`:
- `.github/workflows/mirror-to-osp.yml` — detects position before GitHub mirror work.
- `.github/workflows/mirror-osp-to-gitlab.yml` — detects position before GitLab mirror work.
- `.github/workflows/mirror-chain-dispatch.yml` — exports position/owner/upstream/depth and gates mirror/source-operation jobs.
- `.github/workflows/notify-poller.yml` — suppresses notification polling for mirror nodes.

Static source search also identifies `fsa-api/core/adapters/codebase/sync.sh`
and `scripts/reconcile-identity-assets.sh` as independent role/identity
implementations rather than consumers of the shared helper. This is evidence
of multiple classification paths, not proof that no additional dynamic or
generated consumers exist.

## Non-negotiable ownership

- #1011: sole authorization gate.
- #1168: sole canonical engine/domain registry.
- #1175: sole engine-to-workflow binding mechanism.
- #1136: sole workflow dispatch authority.
- #1237: operation identity, proof and adapter boundary.
- #1149: provider integration boundary.
- #1306: operating-mode, evidence, policy composition and classification.

A classification, policy result, advisory recommendation or successful API
read never constitutes authorization. Unknown, stale, conflicting, incomplete
or unavailable evidence remains unknown/hold. Skipped work is not success.

## Static reference-resolution evidence

The companion `scripts/fsa_consumer_reference_resolver.py` now provides a
second, offline evidence layer for statically visible local references:

- GitHub local reusable-workflow paths.
- GitLab local/file include paths.
- Literal shell `source` and `.` paths.
- Repository-local Python imports.

Its output distinguishes resolved edges from dynamic, missing, external-or-
unresolved and unreadable references. It is not a runtime call graph and does
not prove workflow/job reachability, authorization, or side effects. See
`DOCS/fsa-consumer-reference-resolution-v1.md` and the deterministic tests.

This narrows the manual search space but does not close the reconciliation
gates. Remote/project/component includes, dynamic expressions, YAML semantics,
shell control flow, import hooks, generated content and provider runtime
behavior remain unresolved and must stay explicitly unknown/hold.

## Next reconciliation work

- Run the v2 scanner against a checkout of the exact PR head and preserve its JSON
  output as a review artifact.
- Resolve every local reusable workflow and GitLab include recursively.
- Trace shell sources, Python imports, environment-derived paths and dynamic
  workflow expressions.
- Expand the matrix to every concrete job and function; split multi-purpose
  workflows into job-level rows.
- Add offline parity fixtures for Bash, Python, GitHub Actions and GitLab CI.
- Keep protected dispatch and live enforcement disabled until separate scoped
  authorization and exact-head evidence exist.

## API route authentication and method enforcement audit

This section records a source-level review of the route manifests and all
three configured HTTP backend adapters. It is not evidence that a particular
server instance is deployed or reachable, and it does not replace deployment
or network verification.

### Route metadata is not currently an enforcement boundary

The manifests document `auth: true` as bearer-token protection and
`method` as HTTP method policy. However:

- `fsa-api/uaa/lib/routes.sh::routes_to_shell2http_args` emits only alternating
  path and `bash <script>` arguments. It drops both `auth` and `method`.
- `routes_to_hooks_json` creates a webhook `X-Hook-Secret` value-match only
  when a route has a `secret` field. It does not translate `auth: true` or
  `UAA_AUTH` into bearer authentication. An auth-marked route without a
  secret therefore has no route-level trigger rule generated by this adapter.
- `fsa-api/uaa/server/deploy-cgi.sh` chmods the adapter script and symlinks it
  directly into the CGI directory. It does not add an authentication or method
  enforcement wrapper for `auth: true` routes.
- `fsa-api/uaa/server/start.sh` describes `UAA_AUTH` as not yet verified and
  restricts the server to loopback addresses before and after CLI overrides.
  It selects one of the three backend adapters above.

**Conclusion:** route-manifest `auth` and `method` declarations are metadata
only in the inspected adapter wiring; no verified common enforcement path was
found. The loopback-only host guard is a critical containment control and must
remain in place. Do not expose any backend on a non-loopback interface until
each backend has an independently tested, fail-closed enforcement wrapper.

### Provider dispatch and mutation adapters

| Entrypoint | Provider operation observed in source | Local checks observed | Authority / reconciliation gap | Status |
|---|---|---|---|---|
| `core/adapters/workflows/run.sh` | GitHub Actions workflow dispatch; GitLab pipeline trigger; Gitea/Forgejo Actions dispatch | Workflow name required; GitHub path resolves a local workflow, checks a toggle and quota; no common operation-bound authorization in this adapter | Provider calls are made directly (GitLab/Gitea via Python urllib; GitHub via `fsa_api_post`); dispatch authority #1136 and exact authorization #1011 are not visibly invoked here | **Hold; multi-provider dispatch gap candidate** |
| `core/adapters/docs/dispatch.sh` | GitHub Actions workflow dispatch | Workflow name required; local resolution, docs workflow allowlist and quota | Allowlist narrows names but is not authorization; direct provider POST does not visibly route through #1136 | **Hold; dispatch gap candidate** |
| `core/adapters/chain/flush.sh` | GitHub Actions `full-chain-flush.yml` dispatch | Input/force handling and quota checks | Direct provider dispatch; no visible #1136 or operation-bound #1011 call in inspected adapter | **Hold; high-impact dispatch gap candidate** |
| `core/adapters/deployments/dispatch.sh` | GitHub workflow dispatch or GitLab pipeline trigger selected from deployment configuration | Deployment ID lookup and quota check | Config lookup binds a deployment record but direct provider API calls bypass visible #1136 / #1011 integration | **Hold; cross-deployment dispatch gap candidate** |
| `core/adapters/codebase/sync.sh` | GitHub workflow dispatch; force path selects `critical-deploy-gitlab.yml` | Role inference, dry-run branch for non-force, quota check | Duplicated role classifier and direct GitHub POST; force path does not honor the ordinary dry-run guard | **Hold; force-path and dispatch gap candidate** |

These are source observations, not proof that no middleware exists elsewhere.
The route wiring reviewed above does not establish a verified bearer/method
wrapper, but the full deployed HTTP topology and every possible upstream proxy
or network control have not been independently verified. Therefore describe
these as source-level enforcement gaps and deployment risk, not as proof of
public unauthenticated exposure.

### Required offline conformance work

Before any backend can be considered for wider deployment, add deterministic
tests that exercise the same shared route contract against shell2http, webhook
and CGI adapters. At minimum:

1. Missing, incorrect and correct bearer credentials for every auth-marked
   route.
2. Allowed and disallowed HTTP methods, including unsupported method metadata.
3. Webhook routes with missing, empty and configured secrets.
4. Malformed YAML, duplicate route paths, missing scripts and unknown metadata.
5. Fail-closed behavior when a backend cannot enforce a declared requirement.
6. Confirmation that the default server bind remains loopback-only.
7. No adapter may silently drop `auth` or `method` declarations.

The tests must not start a live server, call provider APIs, alter host binding,
or enable any route. If a backend cannot satisfy a requirement through a
verified wrapper, its safe result is a startup/configuration refusal, not
implicit permission. Authentication implementation must reuse the existing
security/authorization ownership; it must not create a competing credential
store or authorization gate.

### Scope and next action

No API server, adapter, host-guard, credential, route manifest or production
behavior was changed in this audit. The next implementation slice is an
offline-only backend conformance harness and static route-contract validator,
followed by exact-head tests. Any eventual runtime remediation remains subject
to the existing #1011 authorization gate and separately scoped approval.


### Additional direct provider-dispatch entrypoints and callers

A second static search outside the HTTP adapter directory found these additional
provider mutation/dispatch paths. This is a confirmed-hit inventory, not an
exhaustive call graph; code search and caller discovery can miss dynamic
invocation, generated scripts, or indirect shell execution.

| Entrypoint | Provider operation observed | Callers / local controls | Authority / reconciliation gap | Status |
|---|---|---|---|---|
| `core/adapters/repos/onboard.sh` | Direct GitHub Actions dispatch of `onboard-repo.yml` through the adapter API helper | Route is declared `auth: true`; adapter validates repo name, checks quota and honors `BODY_dry_run` | Route auth is not enforced by inspected backends; direct provider POST does not visibly invoke #1136 / #1011 | **Hold; onboarding dispatch gap candidate** |
| `scripts/dispatch-and-wait.sh` | Direct GitHub Actions workflow-dispatch POST; also cancels the exact child run on owned-run timeout | Shared helper used by critical deploy, onboarding, flush-stage, pre-mirror CI and other orchestration paths; validates JSON inputs, applies quota/capacity checks, correlates run IDs and polls completion | It is a reusable dispatch helper, not the canonical #1136 authority; no visible exact-operation #1011 authorization boundary | **Hold; highest-leverage shared dispatch consumer** |
| `scripts/critical-deploy-github.sh` | GitHub commit/tree/ref writes, queued/in-progress run cancellation, and direct workflow dispatch | Called by `critical-deploy-all.yml`, `critical-deploy-github-osp.yml`, and `critical-deploy-github-ooc.yml`; has local `DRY_RUN` branches | Direct provider writes and dispatches are not visibly routed through #1237 / #1136 / #1011 | **Hold; multi-operation mutation path** |
| `scripts/critical-deploy-gitlab.sh` | GitLab repository push, pipeline cancellation, schedule pause/resume, and pipeline trigger | Called by the GitLab critical-deploy workflow; per-phase `DRY_RUN` checks exist | Direct GitLab mutations have no visible shared operation proof or #1011 authorization integration | **Hold; cross-provider mutation path** |
| `scripts/rerun-after-rate-limit.sh` | Direct GitHub workflow-dispatch POST after rate-limit recovery | Invoked by `.gitlab-ci.yml` scheduled poller and `.github/workflows/rate-limit-rerun.yml`; has a true no-dispatch `DRY_RUN` branch and a loop-guard input | Direct POST bypasses visible #1136 / #1011 integration | **Hold; scheduled retry dispatch gap candidate** |
| `scripts/trigger-readme-update.sh` | Batched direct GitHub workflow-dispatch POSTs to `update-readmes.yml` | Invoked by `.github/workflows/trigger-readme-update.yml`; `--dry-run` sets the child workflow's `dry_run=true` input but still sends dispatch POSTs | Its flag is a downstream work-mode request, not a no-dispatch dry run; direct POST bypasses visible #1136 / #1011 integration | **Hold; dry-run semantics and dispatch gap candidate** |

The reusable `dispatch-and-wait.sh` helper is a useful migration choke point,
but migrating it alone would not close the graph: the API adapters and the
GitHub/GitLab critical-deploy and retry utilities above also perform direct
provider operations. Conversely, callers that delegate to this helper should
be recorded as indirect consumers rather than miscounted as independent
dispatch authorities.

### Server route-set completeness boundary

`fsa-api/server/fsa-start.sh` merges UAA routes and FSA routes, then
optionally adds a consumer route manifest when
`fsa-api/config/fsa-consumer.yml` enables a sidecar consumer with
`serve_alongside_fsa: true`. The offline route auditor now discovers that
configured third manifest and holds if the enabled sidecar has no route file.
The current repository config has the consumer disabled; a separately served
consumer (`serve_alongside_fsa: false`) is outside this FSA server audit and
needs its own backend review.

Static searches used for this extension included workflow-dispatch URL
patterns, GitLab pipeline API paths, helper names, and known callers. They do
not prove that every direct provider write, indirect invocation, or dynamically
constructed endpoint has been found. Residual inventory status remains
**incomplete / unknown**, not complete.


### Backend-specific route script-root normalization

The initial source review found that the merged FSA server passed UAA and FSA
route scripts through inconsistent roots. This was corrected on this draft
feature branch, without merging or activating the server:

- `fsa-api/server/fsa-start.sh` now prefixes UAA-relative route scripts with
  `uaa/` during merge. FSA scripts remain relative to `fsa-api/`, and the
  scaffolded consumer scripts already use `consumer/...` paths relative to
  the same root.
- The merged server now passes `FSA_API_ROOT` as the explicit third
  `SCRIPT_ROOT` argument to `fsa-api/uaa/server/deploy-cgi.sh`.
- The CGI deployer uses that supplied root for merged FSA routes. Standalone
  UAA startup omits the argument and retains its UAA-local default.
- The offline route auditor mirrors the normalization and checks the actual
  UAA + FSA manifests against all three backend roots. Regression tests assert
  that every current merged route resolves to an existing file.

This is a source-level correction on an unmerged branch, not proof of runtime
execution or deployment. The loopback-only guard remains unchanged. The
authentication and HTTP-method enforcement gaps described above remain
unresolved; path resolution does not authorize a route or make a backend safe
for non-loopback exposure.


The CGI deployer also had a basename-collision defect: its default
`cgi_name` was `basename(script)`, so repeated names (for example
`list.sh` and `status.sh`) could replace earlier symlinks. The feature
branch now preflights the complete manifest and refuses deployment before
filesystem mutation when a script is missing/outside the root, a CGI name is
invalid, or effective CGI names collide. The current manifests still contain
collisions, so CGI remains held pending unique route names and a verified
Apache URL mapping. The offline auditor also checks webhook hook-ID collisions
and duplicate route paths. These checks are source/fixture evidence only;
they do not test Apache or a running service.


### Further direct provider mutation and dispatch consumers

A targeted follow-up search of workflow-dispatch endpoints and provider write
helpers found additional paths outside the previously listed adapters. These
are confirmed source hits; the overall inventory remains incomplete because
dynamic invocation and generated/remote callers are not fully resolved.

| Entrypoint | Provider operation observed | Callers / local controls | Authority / reconciliation gap | Status |
|---|---|---|---|---|
| `scripts/import-repo.sh` | Imports/pushes repositories to provider targets; optionally updates `registered-imports.json` through the GitHub Contents API and dispatches `sync-registered-imports.yml` | Called by `.github/workflows/import-repo.yml` and `.github/workflows/fork-neon-repos.yml`; immediate sync is conditional on `ONGOING_SYNC=true` | Cross-provider repository writes, registry mutation and direct workflow dispatch are not visibly routed through #1237 / #1136 / #1011 | **Hold; import + registration + dispatch mutation path** |
| `scripts/quota-monitor.sh` | Direct GitHub workflow dispatch after quota recovery when `TARGET_WORKFLOW` is set | Called by `.github/workflows/quota-monitor.yml`; `DRY_RUN=true` prevents dispatch in quota mode; workflow also supports monitor-only and watch modes | A reusable recovery utility dispatches directly rather than requesting #1136; no visible exact-operation #1011 check | **Hold; quota-recovery dispatch consumer** |
| `scripts/setup-osp-mirrors.sh` | Creates/updates mirror workflow files, sets repository Actions secrets, and disables selected mirror workflows across OSP/OOC repositories | Called by `.github/workflows/setup-osp-mirrors.yml`, manual GitLab CI job `setup-ospf1896-mirrors`, and `scripts/sync-template.sh` | Cross-repository contents, secret and workflow-state writes have no visible shared operation proof or #1011 authorization boundary | **Hold; cross-repository configuration mutation path** |
| `scripts/sync-template.sh` | Creates repositories and commits/updates template files across target repositories; CREATE mode can invoke OSP/OOC mirror setup | Supports CREATE, INJECT and PROPAGATE modes; has `DRY_RUN` guards on content/repository operations and `SKIP_OSP_SETUP` for mirror setup | Broad multi-repository mutation path; local dry-run is not a substitute for exact-operation authorization and provider operation proof | **Hold; high-impact template propagation consumer** |

These rows expand the confirmed-hit inventory but do not establish a complete
call graph. In particular, the workflows and scripts that invoke these helpers
must be traced to exact target repositories, refs, resources, credentials,
operation boundaries, dry-run semantics and rollback evidence before migration.
