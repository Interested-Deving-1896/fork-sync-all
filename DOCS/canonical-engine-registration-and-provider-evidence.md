# Canonical Engine Registration, Workflow Binding, and Provider Evidence Contracts

## Ownership and sources of truth

This proposal composes the existing FSA authorities; it does not create a second registry, dispatcher, or authorization service.

- **#1168 — canonical engine registration.** `config/domain-engine-manifest.json` remains the only engine/capability registry. Its existing entry fields define stable IDs, kind, owner, lifecycle, contract version, safety class, capabilities, dependencies, implementation entrypoints, supported interfaces, and notes. Candidate records remain `pending` until #1168 accepts the registry contract and the implementation evidence.
- **#1175 — engine-to-workflow binding.** Workflow bindings remain a many-to-many relation stored on the engine entry. The new `schemas/domain-engine-workflow-binding.schema.json` makes an operational binding provider-specific and verifiable. A source file or validation workflow alone is not an operational binding.
- **#1136 — Workflow Dispatch Engine.** It remains the only workflow catalog/dispatch owner. These adapters collect evidence; they do not dispatch.
- **#1011 — Global Authorization Gate.** It remains the sole authorization authority. The binding schema requires every operational binding to declare #1011 authorization and a safety mode. No adapter can grant permission or promote a lifecycle.

## Registration contract

A registry entry uses the existing canonical manifest shape:

- `id`: stable lowercase dotted/dashed identifier; aliases never replace canonical IDs.
- `kind`: `engine` or reusable `capability`.
- `owner`: accountable issue/team/subsystem.
- `lifecycle`: `pending`, `planned`, `partial`, `operational`, `blocked`, or `deprecated`.
- `contract_version`: explicit version for compatibility.
- `safety_class`: `read_only`, `planned_mutation`, `mutation`, or `protected_mutation`.
- Engine entries declare `provides`, `consumes`, `dependencies`, `implementation.entrypoint`, `supported_interfaces`, and `workflow_bindings` where known.
- Capability entries retain typed inputs, outputs, errors, side-effect declarations, implementation engines, and consumer engines.

Registration and implementation are separate facts. Presence in the manifest does not prove that the implementation exists, is reachable, has a provider adapter, or is operational. All current candidate lifecycle values are preserved; this change does not promote any entry.

This PR adds `agnostic-layered-change-gates` and `change-gate.provider-evidence-collection` as **pending** candidate records. The GitHub and GitLab test bindings are explicitly `partial` and `validation_only`; the operational binding remains `missing`. This is a proposal for #1168/#1175 acceptance, not an acceptance decision.

## Workflow binding contract

Legacy `missing`, `planned`, and `partial` bindings may remain sparse while evidence is incomplete. An `operational` binding must declare:

- provider: `github_actions` or `gitlab_ci`;
- canonical repository/project identity and workflow/job identity;
- provider-specific workflow file (GitHub Actions) or job name (GitLab CI);
- invocation type and explicit event types;
- role, permission declarations, and safety mode;
- required #1011 authorization mode;
- a verification description and machine-readable verification contract requiring exact head SHA, exact base SHA, and a postcondition.

An engine cannot be considered operational merely because its test workflow runs. Operational status requires a real invocation path and independent exact-revision postcondition evidence. Validation-only bindings remain `partial` and are not counted as operational.

## Provider evidence adapter contract

`schemas/provider-evidence-snapshot.schema.json` describes the common evidence shape consumed by the layered gate evaluator. `scripts/provider_evidence_adapters.py` supplies two provider-specific collectors over injected, authenticated, read-only API clients:

### GitHub Actions / pull requests

The `GitHubRestEvidenceClient` uses the GitHub REST API and requires a caller-injected token with `pull-requests:read`, `actions:read`, and `contents:read`. The client supplies PR metadata, source and target branch read-back, workflow runs for the exact head SHA and `pull_request` event, and jobs for each exact run ID/attempt. The adapter requires the workflow-run PR metadata to include the exact target/base SHA. It preserves the workflow path as the workflow identity and the workflow run ID plus `run_attempt` as invocation identity. It does not choose the newest run when multiple attempts are ambiguous.

### GitLab CI / merge requests

The `GitLabRestEvidenceClient` uses the GitLab REST API and requires a caller-injected token with `read_api` scope and an explicit HTTPS API base URL. It supplies MR metadata, source and target branch read-back, pipelines scoped to the exact MR IID, and jobs for those pipelines. Only `merge_request_event` pipelines at the exact source SHA are considered. GitLab job IDs are unique run identities; the adapter uses attempt 1 because each retry is a separate provider job ID. Duplicate check names remain ambiguous and fail closed.

GitLab's [Merge Requests API](https://docs.gitlab.com/api/merge_requests/#retrieve-a-merge-request-diff-version) distinguishes the merge base from the target branch tip: `diff_refs.start_sha` is used as the target-tip SHA for that diff version; `diff_refs.base_sha` is the merge-base SHA and must not be substituted for the target tip. The adapter compares the diff-version target tip with a fresh target-branch read-back. A moved target branch is therefore stale/inconsistent rather than silently accepted.

### Shared fail-closed rules

- Every required check must resolve to exactly one observation for the expected provider event, repository, workflow/job identity, head SHA, and base SHA.
- Missing, duplicate, ambiguous, stale, wrong-event, wrong-repository, or wrong-revision evidence raises `ProviderEvidenceError` or yields an explicitly inconsistent branch observation.
- The adapter does not infer success from skipped, neutral, cancelled, pending, missing, or unknown jobs.
- The adapter receives `observed_at` from its caller. Freshness policy remains in the layered evaluator.
- Tokens are injected by the caller; the REST clients do not read secrets or environment variables. HTTP transport is GET-only, HTTPS-only for GitLab, redirect-rejecting, response-bounded, and pagination-bounded. Authenticated live collection has not been run or configured in CI.
- No provider writes, comments, labels, approvals, merges, dispatches, ref updates, settings changes, or mirror propagation are performed.

## CI and validation

GitHub's existing Validate Config path runs the repository pytest suite for script/schema/test changes. The GitLab CI definition adds a matching provider-adapter and manifest-contract test job for MR events and main-branch pushes. A GitLab job definition is not evidence that a GitLab pipeline has executed; exact GitLab mirror execution must be observed separately.

The tests use fake read-only clients and a fake HTTP transport. They verify provider event identity, exact head/base binding, retry/run identity, missing and duplicate checks, branch movement, token-header use, HTTPS enforcement, pagination, and schema conformance. These offline tests establish adapter contract behavior only; they do not prove live provider connectivity or operational binding.

## Acceptance and activation sequence

1. #1168 accepts the canonical registration contract and registry inventory.
2. #1175 accepts the provider-specific workflow-binding contract and verifies real operational invocation paths.
3. #1136 integrates the evidence adapters with its catalog/run-tracking responsibilities without creating a second dispatcher.
4. #1011 independently authorizes any protected operation. Adapters remain read-only.
5. GitHub and GitLab exact-head CI are observed separately; skipped jobs are not passes.
6. Production enforcement remains disabled until exact-head provider evidence, independent review where required, writer-boundary revalidation, and the existing global deferral criteria are satisfied.

This proposal does not merge itself, request independent review, activate a merge gate, or change provider settings, credentials, protected environments, or downstream mirrors.
