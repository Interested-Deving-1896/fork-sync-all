# FSA Enforcement & Verification Engine

Related issue: [#1326](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1326)

## Purpose

The Enforcement & Verification Engine ensures approved requirements are enforced at the actual protected writer boundary, then independently verifies resulting state using fresh, attributable evidence. Enforcement and verification are separate capabilities: an authorization decision is not proof that a writer enforced it, and a writer acknowledgement is not independent proof that the intended state exists.

## Ownership

- #1011 remains the sole Global Authorization Gate.
- #1254 provides policy evaluation consumed by #1011.
- #1240 owns immutable mutation plans, execution correlation, idempotency, and partial-failure/compensation handling.
- #962 owns the overarching lifecycle and orchestration.
- #1272 owns assurance artifacts, evidence contracts, readiness, and reviewability.
- Domain engines and provider adapters retain actual writer boundaries and domain registries.
- Existing audit/monitoring systems remain authoritative for durable records.

This engine coordinates evidence and assessment. It does not create a second authorization gate, mutation engine, scheduler, provider registry, or audit journal.

## Enforcement protocol

1. Inventory every protected writer and alternate path for the operation, including API/GraphQL, CLI, shell, workflow, CI, fallback transport, force-flag, and downstream paths where relevant.
2. Resolve a deterministic operation plan and exact provider/instance/resource/action scope.
3. Obtain a fresh #1011 decision bound to caller, credential class, plan digest, target, inputs, policy revision, and expiry.
4. Revalidate the decision, plan, preconditions, target identity, and provider-native protections immediately at the actual writer boundary.
5. Fail closed if the guard or provider protection is absent, unavailable, stale, or mismatched.
6. Record coverage and evidence references; report gaps rather than silently repairing them.

## Initial protected-writer inventory (read-only)

| Writer/path | Observed behavior | Assessment |
|---|---|---|
| `POST /api/fsa/codebase/sync` → `fsa-api/core/adapters/codebase/sync.sh` | `force=true` selects `critical-deploy-gitlab.yml` (direct GitLab push path). | The old `dry_run=true` bypass when `force=true` is fixed on this branch; the writer still lacks demonstrated #1011/#1240 boundary validation. |
| UAA route enforcement | `fsa-api/uaa/config/routes.yml` declares auth/method metadata, but `routes_to_shell2http_args` emits only path/script pairs. `routes_to_hooks_json` emits command/secret data but not route auth/method metadata. `UAA_AUTH` unset is accepted by the existing helper, so adapter-level checks are not a global boundary. | Manifest declarations are not proof of enforcement. UAA server launcher remains loopback-only while backend coverage is incomplete. CGI deployment path still requires separate tracing. |
| FSA API route enforcement | `fsa-api/config/fsa-routes.yml` declares auth/method metadata; `fsa-api/server/fsa-start.sh` merges routes and uses the same shell2http converter, which drops those fields. | Treat metadata as descriptive, not enforced. FSA host guard remains loopback-only; do not relax it. |
| Workflow dispatch — GitHub | `POST /api/fsa/workflows/:name/run` → `core/adapters/workflows/run.sh` resolves a workflow and checks toggle/quota, then calls the GitHub workflow-dispatch API. It subsequently queries `per_page=1` and reports the latest run, not a run correlated to this exact invocation. | Direct provider writer; no shared #1011 decision or #1240 immutable-plan validation was found at the write boundary. Latest-run lookup is not reliable execution correlation. |
| Workflow dispatch — GitLab | The same adapter resolves a GitLab project then POSTs `/pipeline` with caller ref/variables. Invalid JSON inputs are caught and silently replaced with an empty object. | Direct provider writer; malformed input is normalized instead of rejected, and no shared gate/plan check was found. |
| Workflow dispatch — Gitea/Forgejo/Codeberg | The adapter POSTs directly to the provider Actions dispatch endpoint with caller ref/inputs. Codeberg is routed through the Forgejo-compatible path. | Direct provider writer; no shared gate/plan check was found. |
| Remote deployment dispatch | `POST /api/fsa/deployments/:id/dispatch` → `core/adapters/deployments/dispatch.sh` loads a configured deployment and POSTs to GitHub workflow-dispatch or GitLab pipeline-create. Invalid JSON inputs are silently replaced with an empty object; workflow and ref are caller supplied. | Direct provider writer; deployment configuration identifies a target but does not itself authorize the operation or bind it to an immutable plan. |
| Docs workflow dispatch | `POST /api/fsa/docs/dispatch` → `core/adapters/docs/dispatch.sh` resolves a workflow, checks a docs/publishing allowlist, then calls GitHub workflow-dispatch. Ref and inputs remain request values. | Allowlisting narrows workflow selection but is not authorization or plan binding. |
| Other FSA mutating route declarations | `fsa-api/config/fsa-routes.yml` also declares write-capable routes for repo onboarding, notification triage, chain flush, BDFS export/import, skills validate/export, support-bundle create/send, and toggle changes. | Manifest-derived candidate inventory only. Each adapter, workflow handoff, provider call, fallback and downstream writer still requires code-level tracing. |

This is a partial inventory, not a claim that all FSA writer paths have been found. The inspected source paths are on branch `feat/enforcement-verification-engine-1326`; exact file revisions are represented by the PR head. The remaining graph must include API backends (including CGI), all adapters and fallback paths, workflow-side credential/write steps, GitLab CI writers, direct CLI/REST calls, dynamic dispatches, and downstream propagation. Untraced paths remain unknown/unverified, not safe by assumption.

### Required remediation order

1. Establish the canonical #1011 decision request/response and validation contract, including decision identity, expiry, one-time use, caller/credential class, exact provider/instance/target, mutation class, plan digest, inputs, policy revision, and trusted deferrals. Do not invent a parallel token or policy format here.
2. Reuse #1240's immutable plan and operation correlation; reject malformed/ambiguous input rather than silently substituting defaults for protected operations.
3. Integrate the shared dispatch-policy layer before each dispatch and repeat validation immediately at every actual provider writer. A route-level check alone is insufficient.
4. Add negative tests for direct GitHub/GitLab/Gitea/Forgejo dispatch, force flags, arbitrary refs/inputs, malformed JSON, alternate API backends, workflow-side raw provider calls, and downstream propagation.
5. Keep all uncovered paths blocked and preserve loopback-only API exposure until route-level authentication and method enforcement are implemented and tested for every enabled backend.

## Coordination with writer-boundary coverage (#1352) and dispatch inventory (#1340)

The repository's newer ownership decisions make the boundary explicit:

- #1352 owns the canonical implementation/assurance work for writer inventory, call-graph coverage, final-boundary gate integration evidence, negative bypass coverage, and coverage reporting. It remains subordinate to #1011 and does not decide authorization.
- #1340 owns dispatch-route inventory and provider-writer/capability distinctions. Its route map is an input to #1352's writer coverage; neither issue creates a second dispatcher or authorization authority.
- #1326/#1327 owns the Enforcement & Verification assessment and evidence-consumption foundation. Its evaluators should consume revision-pinned writer descriptors and coverage evidence from #1352, and independent readback observations through #962/#1059/#1060. The partial source inventory in this document is a contribution to those canonical inventories, not a competing registry or claim of completeness.
- #1240 remains the immutable plan/idempotency/execution coordinator; #1011 alone decides authorization; #962 owns lifecycle and final verification/reconciliation.

The current source-level observations above must be reconciled into #1352/#1340's complete revision-pinned graph before any writer-boundary integration is attempted. Do not add a local gate API, authorization token, writer registry, execution journal, or postflight state machine to this PR.

## Independent verification protocol

1. Read back postconditions through a separate read-only observation path wherever possible.
2. Bind every observation to operation ID, plan digest, provider/instance, target, expected and observed state, source revision, collector, evidence reference, timestamp, pagination/coverage completeness, and freshness window.
3. Distinguish independent readback from writer-reported response, dispatch acceptance, workflow/pipeline status, and test evidence.
4. Treat stale, missing, contradictory, wrong-target, partial, unavailable, malformed, unredacted, or incompletely paginated evidence as unverified.
5. Reuse #962's Verify stage and #1059/#1060 postflight semantics; this engine must not introduce a competing lifecycle result model.
6. A verified report is an assessment only. It always records `protected_action_permitted=false`.

If an independent path is unavailable, report writer-reported evidence and an unverified result. Do not promote a success response into independent verification.

## Contracts and initial implementation

- `schemas/enforcement-assessment-v1.schema.json` defines scope-bound enforcement state and per-writer coverage. It fixes authorization authority to #1011 and `protected_action_permitted=false`.
- `schemas/verification-report-v1.schema.json` requires evidence reference, collector, source revision, and expected/observed state for every observation.
- `fsa_assurance/enforcement.py` implements a pure offline writer-coverage assessor. It requires exact scope/revision binding, a complete expected-writer inventory, fresh guard evidence, and returns only readiness for separately authorized activation; it never grants permission.
- `fsa_assurance/verification.py` implements a pure offline postcondition evaluator. It requires exact operation/plan/provider/instance/target binding, recognized evidence source kinds, and complete fresh/redacted evidence provenance. Both evaluators perform no provider I/O, filesystem I/O, authorization, or mutation.
- `tests/test_enforcement_verification.py` covers fresh independent readback, writer-acknowledgement rejection, skipped status, target mismatch, expiry, duplicate observations, redaction, malformed source/status values, and missing provenance.
- `tests/test_enforcement_assessment.py` covers complete/missing writer inventory, unguarded and unverified writers, stale evidence, revision/scope mismatch, duplicate writers, and not-applicable justification.

The enforcement assessor can report `ready_for_separately_authorized_activation` only when every expected writer has fresh, revision-bound guard evidence; missing or malformed inventory is unknown, while unguarded/unverified/unavailable writers block readiness. This is not production activation. The verification evaluator requires at least one fresh independent successful readback, exact operation/plan/provider/instance/target binding, recognized source kinds, and complete observation provenance. It fails closed on non-success observations and always returns `protected_action_permitted=false`. It consumes evidence; it does not fetch or authenticate evidence sources and is not a substitute for schema validation.

## Production boundary

This initial contract/evaluator phase performs no live writes and does not activate production enforcement. Writer-boundary integration requires a complete writer inventory, canonical #1011/#1240 contracts, negative bypass tests, independent review, exact-head CI, and separately scoped authorization. Production activation must be a separate target-bound rollout with rollback and independent post-activation verification.
