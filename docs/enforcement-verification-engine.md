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
| `POST /api/fsa/codebase/sync` → `fsa-api/core/adapters/codebase/sync.sh` | Authenticated route dispatches a source-repository GitHub Actions workflow. `force=true` selects `critical-deploy-gitlab.yml` (direct GitLab push path). | Guard coverage is not established by this inspection. The adapter's `dry_run=true` condition is bypassed when `force=true`; this is a concrete fail-closed gap requiring a separate guard and negative tests. No dispatch was performed. |

| UAA route enforcement boundary | `fsa-api/uaa/config/routes.yml` declares `auth: true` and HTTP methods, but `routes_to_shell2http_args` emits only path/script pairs and drops those fields. `auth_check` returns success when `UAA_AUTH` is unset; individual adapters must call it. The filesystem write adapter does call it, but manifest metadata alone does not enforce it. | Per-route authorization is not established by manifest metadata alone. Keep non-loopback exposure blocked; audit shell2http, CGI, and webhook paths separately. |
| FSA API route enforcement boundary | `fsa-api/config/fsa-routes.yml` declares `auth: true` for mutating endpoints, but `fsa-api/server/fsa-start.sh` merges routes and passes them to the same `routes_to_shell2http_args` converter, which drops `auth` and `method`. The FSA server independently restricts itself to loopback through `host-guard.sh`. | Treat `auth: true` as descriptive metadata, not an enforced guard. Keep non-loopback exposure blocked until each backend has verified route-level auth and method enforcement. |
| Workflow dispatch | `POST /api/fsa/workflows/:name/run` → `core/adapters/workflows/run.sh`. It dispatches GitHub Actions, triggers GitLab pipelines, and dispatches Gitea/Forgejo actions. It checks workflow existence/toggles/quota on the GitHub path, but the inspected adapter has no shared #1011 decision or immutable-plan validation at the write boundary. | Protected writer; direct provider dispatch exists on multiple platforms. Guard coverage is not established. |
| Remote deployment dispatch | `POST /api/fsa/deployments/:id/dispatch` → `core/adapters/deployments/dispatch.sh`. It sends GitHub workflow-dispatch or GitLab pipeline-create requests using deployment configuration. | Protected writer; provider-native write is in the adapter. No #1011 decision or independent postcondition readback was found in the inspected path. |
| Docs workflow dispatch | `POST /api/fsa/docs/dispatch` → `core/adapters/docs/dispatch.sh`. It applies a docs workflow allowlist, then calls the GitHub workflow-dispatch API. | Allowlisting narrows scope but is not authorization. No shared #1011 decision or immutable-plan validation was found in the inspected path. |
| Codebase sync / critical GitLab deploy | `POST /api/fsa/codebase/sync` → `core/adapters/codebase/sync.sh`; `force=true` selects `critical-deploy-gitlab.yml`, which can push to GitLab, cancel pipelines, pause/resume schedules, and trigger a pipeline. The adapter now makes `dry_run=true` unconditional, including when `force=true`. | The dry-run bypass is fixed in this branch, but force still selects a multi-action writer path. It remains unguarded by the shared #1011 boundary in the inspected adapter and must not be used as evidence of end-to-end enforcement. |
| Other FSA mutating route declarations | `fsa-api/config/fsa-routes.yml` also declares write-capable routes for repo onboarding, notification triage, chain flush, BDFS export/import, skills validate/export, support-bundle create/send, and toggle changes. | This is a manifest-derived candidate inventory only. Each adapter, workflow handoff, provider call, fallback and downstream writer still requires code-level tracing and negative tests. |

This is a partial inventory, not a claim that all FSA writer paths have been found. The full inventory must include the API router/auth middleware, every adapter and fallback path, workflow-side credential/write steps, GitLab CI writers, downstream propagation paths, and UAA's shell2http/CGI/webhook backend-specific authentication behavior. Until coverage is complete, enforcement state must remain unverified/blocked for the affected action.

## Independent verification protocol

1. Read back postconditions through a separate read-only observation path wherever possible.
2. Bind every observation to operation ID, plan digest, provider/instance, target, expected and observed state, source revision, collector, evidence reference, timestamp, and freshness window.
3. Distinguish independent readback from writer-reported status, provider status, and test evidence.
4. Treat stale, missing, contradictory, wrong-target, partial, unavailable, malformed, and unredacted evidence as unverified.
5. A verified report is an assessment only. It always records `protected_action_permitted=false`.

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

This initial contract/evaluator phase performs no live writes and does not activate production enforcement. Writer-boundary integration requires a complete read-only inventory, negative bypass tests, independent review, exact-head CI, and separately scoped authorization. Production activation must be a separate target-bound rollout with rollback and independent post-activation verification.
