# FSA #1011 writer and dispatch-path audit (revision-pinned expansion)

**Status:** offline static source audit; expanded but still not a complete repository-wide call graph; no runtime/provider verification.  
**Repository:** `Interested-Deving-1896/fork-sync-all`  
**Audited baseline commit:** `169bd0c5d390988ffe54bc022d400dc6b6eebaf0`  
**Purpose:** map confirmed dispatch and writer boundaries to immutable source blobs and derive machine-readable negative authorization vectors.

## Executive disposition

**DENY / BLOCK live mutation and privileged dispatch on the reviewed paths until a trusted #1011 decision verifier is enforced at every last-responsible writer boundary and independently verified.** The reviewed transport helpers authenticate requests but do not verify an operation-bound #1011 decision. The additional source review found independent writer routes that bypass the shared FSA API helper entirely, including Git pushes, direct GitHub REST mutations, GitLab API operations, workflow dispatch/re-dispatch, and repository settings operations.

This is a static finding about the pinned source snapshots below. It does not prove that every path in the repository is unprotected, nor does it establish the behavior of provider-side middleware or unreviewed code.

## Revision-pinned evidence graph

The machine-readable graph is in `tests/fixtures/1011-writer-call-graph.json`. Each node pins the Git blob SHA at the audited commit; edges identify the observed caller-to-writer relationship and classify it as direct, shared-helper, or workflow-to-script. The graph is intentionally bounded to reviewed examples and is not presented as an exhaustive call graph.

| Boundary / path | Pinned blob SHA | Observed edge or behavior | #1011 treatment |
|---|---|---|---|
| `.github/workflows/full-chain-flush.yml` | `9c8cf140777c61b144c638e18bf605d34b4717d7` | Protected scheduled/manual DAG; dispatches multiple child stages including mirror and GitLab stages | Parent trigger and each child writer require separate exact-scope checks; parent approval is not ambient authority |
| `.github/workflows/mirror-to-osp.yml` | `00132d5bef530ebb07571ec03b7de67ae54f4a5a` | Scheduled/manual mirror workflow with dry-run and force inputs | Gate actual ref updates; dry-run/force flags are not authorization |
| `.github/workflows/sync-forks.yml` | `5c729f0d6b16e6f4967e2471776f6da305a0df5a` | Scheduled/manual workflow with `contents: write`; routes to fork sync | Gate each branch update / API mutation |
| `fsa-api/core/adapters/workflows/run.sh` | `4f482a97d02b297dc60f528c0659f307a0d13500` | GitLab pipeline POST, Gitea/Forgejo/Codeberg dispatch POST, GitHub dispatch through helper | Verify the same provider-neutral decision after resolving actual host/project/repo/ref/workflow/inputs and immediately before POST |
| `fsa-api/core/adapters/chain/flush.sh` | `21d033e1f76d65d6ad6e642f67b4c518b505f754` | Full-chain workflow dispatch through `fsa_api_post` | Gate exact workflow/ref/inputs; children cannot inherit expanded authority |
| `fsa-api/core/adapters/docs/dispatch.sh` | `b8135e117f5f126e401ec8d25c4b17269e383fb2` | Allowlisted docs workflow dispatch through `fsa_api_post` | Allowlist/quota are defense in depth only |
| `fsa-api/core/lib/fsa-adapter.sh` | `a3cbfaa972e5def614c4e2cd3756177041f077b1` | Shared authenticated POST/PATCH/DELETE helpers | Common interception point candidate; currently no #1011 verifier in reviewed helper bodies |
| `scripts/dispatch-and-wait.sh` | `b275e679dc7874e3f655ebc66efb5b1105b69eda` | Child dispatch, run adoption, polling, cancellation and retry support | Each child dispatch and any cancellation needs its own bound authorization check |
| `scripts/rerun-after-rate-limit.sh` | `0ef0b9c8004092eb1c59a03b8c045e740b8ba332` | Re-dispatch after quota recovery with retry marker/default inputs | Retry must revalidate fresh authorization; loop guards do not authorize |
| `scripts/includes/pr-lifecycle.sh` | `c8b9b3e00aee22f0ba80869cdfaf2b760214a34e` | Writes Actions variables (POST/PATCH/DELETE) and re-dispatches workflows | Variable mutation and dispatch are distinct operation classes; each requires decision verification |
| `scripts/mirror-to-osp.sh` | `481b25225594d62f663841fb62deec30701c433d` | Bare-clone + `git push --mirror` to OSP | Bind both endpoints, direction, all refs, expected object IDs, force semantics and digest |
| `scripts/sync-all-forks.sh` | `ced0bc235dc7c07cd3a4908978901041034aecec` | Fork synchronization including merge-upstream API and force-push fallback | Gate every repo/ref write; DRY_RUN/FORCE are not authorization |
| `scripts/import-repo.sh` | `544a74be9e79b3fca2c110b824a9f20254712f1b` | Imports source repositories and can push/mirror/register downstream | Separate authorization for repo creation, ref push, mirror propagation and registration |
| `scripts/clone-org.sh` | `b738ac68d9d1a1e0d2b2d797434485e19481cd5a` | Org cloning; source and destination credentials; push operations | Bind source/destination identities and each created repo/ref; no transitive mirror grant |
| `scripts/rebase-lts.sh` | `107e1bde05543e175707a433fe330820e6a5cabf` | Rebase and force-push to target LTS branch | Explicitly authorize target ref and force update; conflict policy is not authorization |
| `scripts/pin-version.sh` | `9e55baf261af6f58cb5b9300737de672046f6df7` | Pushes pin branch and opens PR through direct API POST | Branch push and PR creation are separate writer boundaries |
| `scripts/manage-repo-settings.sh` | `151b90f9086ac541f7cdcf9008013594cdca352a` | Repository settings apply path | Bind each repo and settings field; check mode is read-only but apply is a writer |
| `scripts/critical-deploy.sh` | `95877f0f36ea68b8900d60b1270b2b08a1f64587` | Optional direct commit/push and workflow dispatch; aggressive queue clear | Commit, push, queue cancellation, and dispatch are separate operation identities |
| `scripts/critical-deploy-gitlab.sh` | `62ff4ee90056a679aa2d2e6dd11a9259751b470d` | GitLab push, pipeline cancellation, schedule pause/resume and trigger | Existing explicit flags are not #1011 proof; no GitLab API was contacted |
| `scripts/provision-maintenance.sh` | `2002ca96a32ec4bbcbb3e78c36106478a57c0a5f` | GitLab project file/schedule provisioning and maintenance API writes | Each project/file/schedule/maintenance operation needs exact authorization |
| `.gitlab-ci.yml` | `2d2ee901981837b5f4cd6f00fa34e452f3fde845` | GitLab CI pipeline includes sync/mirror/maintenance jobs and schedule/manual entrypoints | Pipeline rules and variables do not replace per-writer verification |

### Call graph summary

1. **Workflow entrypoints → orchestration scripts → provider writers:** scheduled/manual workflow events can reach scripts that mutate refs or dispatch additional workflows. Trigger eligibility, workflow permissions, runner identity, concurrency, quotas, and feature flags are not #1011 decisions.
2. **FSA API routes → provider adapters:** `workflows/run.sh` contains provider-specific GitLab/Gitea/Forgejo/Codeberg POST branches and a GitHub dispatch branch; `chain/flush.sh` and `docs/dispatch.sh` call the shared GitHub mutation helper.
3. **Shared helper → direct API mutation:** `fsa-adapter.sh` exposes POST/PATCH/DELETE transport helpers. It is a candidate common interception boundary, but direct curl/Python urllib/API paths elsewhere mean it cannot be the only enforcement point.
4. **Orchestration → direct Git transport:** mirror, import, clone, rebase, OTA and sync scripts can push refs directly. HTTP API interception alone cannot gate Git transport.
5. **Retry/resume/child paths:** rate-limit reruns, PR lifecycle deferrals, and dispatch-and-wait child workflows can create new mutations after the initiating operation. They must carry operation identity but must not inherit or widen authorization implicitly.
6. **GitLab pipeline and maintenance paths:** source includes GitLab-specific direct API and Git transport writers. This audit did not contact GitLab or read credentials.

## Existing containment is not #1011 authorization

The pinned `tests/test_gitlab_writer_containment.py` at baseline blob `718cc461cb39a8f0eca68c8510e89fd2c7020d74` verifies dry-run defaults and explicit GitLab writer-enable/apply flags. Those controls are useful containment but do not cryptographically authenticate an operation-bound #1011 decision. Similarly, existing dispatch correlation tests and transport retry tests verify operational correctness, not authorization.

The `schema/vendor-operation.schema.json` contract remains canonical for operation intent/planning. It is not an authorization decision. The MPEF decision contract is a narrow projection, not a second operation, provider, credential, workflow, evidence, or policy registry.

## Additional direct writer paths pinned in the expanded sample

A second targeted pass over direct API verbs and Git transport calls identified the following additional writer candidates. These are separate from the FSA shared-helper path; the blob pins and roles are also recorded in the graph fixture.

| Path | Pinned blob SHA | Observed mutation class |
|---|---|---|
| `scripts/ota-deliver.sh` | `1b53ecd4d4b8f78a9993a5ec6a0d0b428dea343a` | Branch push and PR creation |
| `scripts/ota-discover.sh` | `8ed53d06f55ff74c01fd37d9ba8eec028c09bcde` | Branch push and PR creation |
| `scripts/ota-reconcile.sh` | `75c981be04c8bffc0b73bdd14e86e3ff78275500` | DELETE, branch push and PR creation |
| `scripts/upstream-prs.sh` | `64bac07dbb52aebe838c3a8209f7e1757064a291` | Force-push upstream refs and API mutations |
| `scripts/repo-manifest.sh` | `9760a6fcfd1dcd2ec237f38c686409c44733b97a` | Repository creation and branch/tag pushes |
| `scripts/sync-template.sh` | `c3778e2085358b84562579c621dadb4bb1320aa0` | GraphQL and repository mutations |
| `scripts/mirror-orgs.sh` | `da9daf078584fe3da9d976e8f30081e93aff88b4` | Repository creation and settings PATCH/POST |
| `scripts/notifications.sh` | `01d8d6b9b0e489cb6f1f0a58681241bf761b5a39` | Notification-state PATCH/DELETE |
| `scripts/cleanup-branches.sh` | `2c45208057626e50cd91612182da1e9fbf14622b` | Branch deletion API |
| `scripts/rotate-token.sh` | `23abcf2359bc17fb0fc2d51d05a8f4bb2747d7dd` | Credential lifecycle / rotation path |
| `scripts/mirror-releases.sh` | `0d23ca503365e9089012ff86615bff4092438cea` | Release creation |
| `scripts/critical-deploy-github.sh` | `6edd945c3f0af4e70bc8f4e6feb1eac40e3bf18b` | Git blob/tree/commit creation and ref update |
| `scripts/resolve-failures.sh` | `d88e53724c17814376f592a8ad15d6182c3c60d8` | Issue/PR/state API mutations |
| `scripts/pr-automation.sh` | `07cd08ba8f388214e291120901615bce8d31b036` | PR and review-state mutations |
| `.github/workflows/delete-stale-repos.yml` | `578a9a9ccd8f078e9bdfcab7e69cc9460d73f08a` | Workflow-side direct repository DELETE calls |

These additions are pinned source-level observations, not runtime findings. The exact reachable caller for every standalone script is not asserted here; the source-graph fixture records direct writer candidates as nodes and uses explicit writer-class edges where the upstream caller was not established. Credential rotation, release operations, and repository deletion remain separately gated and were not executed.

## Machine-verifiable negative test vectors

The fixture `tests/fixtures/1011-writer-negative-vectors.json` contains denial vectors for missing/deny decisions, issuer trust, actor/provider/host/repository/ref/direction/action mismatches, changed plan digest, expiry/revocation, replay, stale expected object IDs, dry-run/live mismatch, child-scope escalation, direct-adapter bypass, and ambiguous/partial completion.

The accompanying `tests/test_1011_writer_negative_vectors.py` validates the vector file's structure, uniqueness, mandatory bindings, expected denial outcome, and coverage. **It validates the test-vector contract only; it does not claim to exercise a production verifier that is not yet implemented.** The vectors are intended to become verifier conformance tests when the trusted issuer and enforcement interface exist.

## Required decision binding

A decision must be bound to at least:
- immutable operation ID and one-time nonce / replay identity;
- issuer identity, trusted signing key ID, signature, policy version, issued-at, expiry and revocation state;
- actor and initiating principal;
- provider, canonical host/tenant, repository/project identity;
- exact operation/action, source and destination, direction, refs, expected object IDs;
- exact resolved workflow/job, ref and normalized inputs for dispatch;
- canonical operation-intent digest and immutable plan digest;
- explicit dry-run/live mode and any bounded child-operation grants.

A schema-valid JSON object, issuer string, token, repository permission, allowlist, dry-run flag, quota result, parent workflow approval, or prior successful attempt is not proof of authorization.

## Negative/adversarial coverage

| Vector group | Required rejection |
|---|---|
| Decision and trust | Missing, malformed, deny, unsigned, unknown issuer/key, invalid signature, unknown policy version |
| Identity and target | Wrong actor, provider, host/tenant, repository/project, source/destination or ref |
| Operation binding | Wrong action, direction, workflow, job, normalized inputs, operation ID or plan digest |
| Freshness and replay | Expired, revoked, not-yet-valid, replayed nonce, stale expected object IDs |
| Mode and delegation | Dry-run/live mismatch, child-scope escalation, unbounded parent grant, adapter bypass |
| Execution outcome | Partial/ambiguous write, lost response, stale read-back, retry after uncertain completion |

## Required implementation sequence

1. Reconcile MPEF's projection with FSA #1011 and canonical `schema/vendor-operation.schema.json`; no competing registries.
2. Establish a trusted issuer/key-verification and policy-version trust root, including expiry, revocation and replay protection.
3. Define one shared decision-verification interface, but enforce it at **all** writer boundaries: common HTTP helpers, direct curl/urllib/API clients, Git transport, provider SDKs, settings, credentials, releases, artifacts, deployments, local execution, dispatch, retry, recovery and child jobs.
4. Normalize and bind the actual resolved target and operation immediately before mutation; reject changed plan digests and stale expected object IDs.
5. Add positive and negative verifier conformance tests, including no-network fake transports proving that denied operations make zero mutation calls.
6. Run exact-head offline tests and ordinary PR-event CI; obtain independent security review. Live provider verification or activation remains a separately authorized phase.

## Snapshot and limitations

At baseline `169bd0c5d390988ffe54bc022d400dc6b6eebaf0`, the recursive Git tree returned `truncated=false`, with 2,265 entries: 201 workflow YAML files, 334 shell/Python/JavaScript/TypeScript files under `scripts/` and `fsa-api/`, and 156 files under `DOCS/` or `docs/`. These counts describe inventory size only.

- The graph is a bounded, revision-pinned sample of confirmed writer and dispatch paths, not a complete repository-wide call graph.
- GitHub code search is not exhaustive; unreviewed workflow and script paths remain.
- The recursive tree was complete, but file contents were fetched selectively. No claim is made that all 201 workflows or 334 script-like files were read.
- No workflow or script was executed; no GitLab endpoint or other provider endpoint was contacted; no credential was read; no provider write, merge, mirror propagation, release, deployment, or production activation occurred.
- No claim is made that all 6,409 FSA-related repositories or every connected repository has been audited.

## Gate decision

**Current disposition: DENY / BLOCK for live mutation and privileged dispatch on reviewed paths.** Keep live writers default-deny until trusted issuer verification, all-transport writer interception, complete source-graph reconciliation, negative verifier tests, exact-head CI, and independent security review are complete. Continue offline audit and fixture development within the authorized scope.
