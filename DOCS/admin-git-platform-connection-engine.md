# Agnostic Admin Git-Platform Connection Engine

## Purpose

The **Agnostic Admin Git-Platform Connection Engine** is a proposed FSA control-plane engine for safely inspecting, planning, applying, and independently verifying administrative configuration on supported Git hosting platforms.

It addresses a specific capability gap: FSA needs a provider-neutral, least-privilege administrative adapter that can manage repository rulesets and branch-protection settings when the provider connection has the required permissions. It is intended to support GitHub first, followed by GitLab and other platforms through separately qualified adapters.

This proposal does **not** grant permissions to the ChatGPT GitHub connector, expand a GitHub App installation's permissions, bypass provider authorization, or make an otherwise read-only integration capable of administrative writes. The provider-side application/installation, token scopes, organization policy, and connected tool must independently expose the required operations. An unavailable permission or endpoint is a hard blocker, not a reason to use an alternate credential or an unapproved route.

The engine is a **pending candidate**. This document does not claim an implementation, live administrative adapter, workflow binding, provider mutation, or operational Full Pipeline membership.

## Responsibilities

1. **Provider and principal discovery** — identify the provider, API instance, canonical repository identity, authenticated principal/application, installation context, and effective permission evidence.
2. **Capability negotiation** — expose an explicit operation-level matrix distinguishing supported, unsupported, unavailable, and unverified operations for each provider adapter and API version.
3. **Read-only audit** — collect rulesets, branch-protection settings, protected refs, bypass actors, required checks, review requirements, merge settings, and relevant repository policy.
4. **Deterministic planning** — calculate a proposed target state and a machine-readable before/after diff from versioned policy inputs and a revision-pinned provider snapshot.
5. **Authorization integration** — require a fresh #1011 authorization decision bound to the exact provider, instance, repository, principal, operation set, current-state digest, target-state digest, and expiry.
6. **Guarded application** — execute only the approved operations supported by the selected adapter, using least-privilege credentials and concurrency/precondition checks.
7. **Independent verification** — perform fresh provider reads and compare actual state with the approved target state; distinguish accepted, applied, verified, divergent, stale, denied, ambiguous, and failed outcomes.
8. **Evidence and recovery** — emit redacted, tamper-evident operation records and actionable recovery/remediation instructions without exposing credentials.

## Modes and operation boundaries

| Mode | Permitted behavior | Side effects |
|---|---|---|
| `discover` | Identify provider, principal and declared capabilities | None |
| `audit` | Read and normalize administrative configuration | Read-only |
| `plan` | Produce deterministic proposed changes and blocked reasons | None |
| `validate` | Check policy, permissions, freshness, authorization and preconditions without writing | None |
| `apply` | Apply the exact approved plan through an explicitly enabled adapter | Protected mutation |
| `verify` | Re-read provider state and verify exact postconditions | Read-only |
| `recover` | Produce a recovery plan from recorded evidence; execution remains separately authorized | None by default |

An adapter must not advertise an operation as supported merely because an endpoint exists in provider documentation. It must declare the exact API operation, required provider permissions, supported API version, request/response schema, pagination behavior, concurrency semantics, and verification method. Capability discovery must be based on authenticated, provider-returned evidence where possible.

## Required controls

- **Least privilege:** separate read-only inspection permissions from administrative write permissions. Do not request organization-wide administration when repository-scoped permissions suffice.
- **Exact target binding:** bind every plan and authorization to canonical provider instance, owner/namespace, repository ID, repository name, and relevant refs. Reject redirects or resource-identity changes.
- **Operation allow-list:** allow only enumerated administrative operations. No arbitrary HTTP method, arbitrary endpoint, raw API URL, shell, GraphQL mutation, or generic request passthrough.
- **Freshness and concurrency:** capture ETags/version identifiers or equivalent where supported; re-read immediately before apply and reject stale plans or changed preconditions.
- **Fail-closed authorization:** missing, stale, ambiguous, mismatched, expired, or unverifiable authorization blocks all writes. User approval of one plan does not authorize a changed plan.
- **No implicit bypass:** preserve and report bypass actors explicitly. The engine must not silently create a maintainer, app, bot, or emergency bypass.
- **Independent review:** AI-generated checks or reviews do not count as independent human approval. No self-review or identity assertion supplied by the caller is accepted as proof of reviewer independence.
- **Credential hygiene:** credentials are injected by a trusted secret provider at execution time; never stored in manifests, repository files, plans, logs, command arguments, artifacts, or evidence bundles.
- **Auditability:** record the authenticated principal and app/installation identity, request/plan digest, policy version, provider operation IDs, timestamps, response classification, and verification evidence. Redact tokens and sensitive response fields.
- **Bounded execution:** enforce request, pagination, response-size, retry, timeout, and rate-limit bounds. Do not blindly retry non-idempotent or ambiguous writes.
- **No unsafe fallback:** if a connector or provider adapter lacks an administrative operation, stop and report the exact missing permission/capability. Do not switch to personal tokens, alternate accounts, raw network access, or another execution channel to evade that limitation.

## Existing Manage Repo Settings workflow audit

The existing `manage-repo-settings.yml` / `scripts/manage-repo-settings.sh` implementation is a separate repository-settings drift tool. Its declarative YAML covers repository metadata, feature toggles, merge-method preferences, topics, vulnerability alerts, and automated security fixes. It does **not** implement ruleset or branch-protection administration. Its check mode is read-only, but its manual `apply` mode performs direct REST mutations using `SYNC_TOKEN`; the workflow declares only `contents: read` for its job token and does not demonstrate an operation-bound #1011 authorization decision, per-operation provider capability proof, or independent read-back of protected settings. Therefore it is not a safe administrative adapter to invoke for the new engine's protected-write scope. The new engine may reuse its declarative drift-reporting concepts, but must not delegate protected writes to this script or inherit its credential path. Any future integration requires a separately reviewed authorization and provider-adapter boundary.


The separate FSA #1011 writer-path audit also records a **DENY / BLOCK** disposition for live mutation on the reviewed paths until a trusted decision verifier is enforced at every last-responsible writer boundary. It explicitly finds that the shared authenticated transport helpers do not themselves verify operation-bound #1011 decisions, and that direct REST and Git transport paths can bypass a single shared helper. This is a bounded static audit, not a complete repository-wide call graph, but it is sufficient to rule out treating the existing transport helper as an authorization boundary. The existing Independent Review Engine documentation likewise records that its current GitHub evidence collector does not collect branch-protection/ruleset policy and that a branch-protection read attempt returned HTTP 403; that result is an access limitation, not evidence that protection is absent. Accordingly, this candidate does not claim that existing review or tracking adapters provide the missing administrative policy read path.

## Initial GitHub adapter scope

The first adapter should be GitHub-specific and explicitly versioned. Its read-only phase should inspect:

- repository identity and visibility;
- repository rulesets and enforcement status;
- ruleset target and ref inclusion/exclusion patterns;
- required status checks and strict/up-to-date behavior;
- pull-request review requirements, approval count, stale-review dismissal, and code-owner review;
- bypass actors, actor types, bypass mode, and current principal's bypass status;
- legacy branch protection where the authenticated integration can read it;
- auto-merge and enabled merge methods.

The initial protected-write capability should be limited to a reviewed allow-list of repository ruleset and branch-protection fields. It must not include organization-wide policy, repository transfer/deletion, credential changes, secrets, Actions permissions, workflow dispatch, branch ref mutation, pull-request approval, merge, release, deployment, or mirror propagation.

The adapter must distinguish GitHub App installation permissions from token scopes and the permissions of the connected ChatGPT integration. A repository metadata response that reports general admin access does not prove that a specific ruleset or branch-protection endpoint is accessible. The adapter must verify each required endpoint and operation separately.

## Provider-neutral contract

A normalized administrative snapshot should contain:

- provider and API-instance identity;
- canonical repository identity and immutable provider repository ID;
- authenticated principal, application, installation and effective permission evidence;
- observation timestamp, API/schema version, pagination completeness and freshness;
- normalized settings with source endpoint and source revision/ETag where available;
- per-field state: verified, divergent, stale, incomplete, unsupported, inaccessible, or unknown;
- redacted raw-evidence references and deterministic snapshot digest.

A change plan should contain:

- unique operation ID and plan schema/policy versions;
- exact provider, instance, repository and principal identities;
- input snapshot digest and observation age;
- complete desired state and minimal ordered operation list;
- per-operation required permissions and provider capabilities;
- before values, after values, preconditions and expected postconditions;
- authorization binding, expiry and explicit mutation classification;
- rollback feasibility, compensating action, and known irreversible effects;
- deterministic plan digest and explicit blocked reasons.

A verification result must be based on fresh provider reads, not merely a successful HTTP response or a write endpoint's acknowledgement. If the provider does not expose a reliable read-back for a field, that field remains unverified and the engine must not report full success.

## Integration with existing FSA engines

- **Agnostic Git Platform Tracking Engine (#1410):** reuse normalized provider identity and state-observation semantics; do not create a competing platform inventory.
- **Global Authorization Gate (#1011):** consume its operation-bound authorization decision; do not implement a parallel authorization authority.
- **Domain-engine registry (#1168):** register this candidate and its reusable capability in the existing manifest only.
- **Workflow binding contract (#1175):** operational workflow binding requires evidence that the workflow invokes the engine and verifies its postconditions.
- **Manage Repo Settings workflow:** audit and reuse existing policy/configuration behavior where appropriate; do not create a competing scheduler or duplicate settings engine.
- **Independent Review Engine:** require independently sourced reviewer identity/evidence and exact-head review evidence before any policy plan that depends on approval requirements can be considered satisfied.

## Delivery sequence and acceptance gates

1. Complete a source-level audit of existing Manage Repo Settings workflow, provider adapters, credential providers, and #1011 authorization integration.
2. Implement provider-neutral schemas, capability declarations, deterministic snapshot normalization and plan generation with offline fixtures only.
3. Implement the GitHub read-only adapter and test pagination, exact-resource validation, host/endpoint allow-lists, redaction, stale evidence, and permission-denied behavior.
4. Implement fake-provider protected-write tests covering authorization binding, stale preconditions, partial failure, timeout ambiguity, concurrency conflicts, and exact read-back.
5. Qualify a dedicated GitHub App installation with only the required repository administration permissions; verify each endpoint against a non-production or explicitly designated test repository.
6. Add protected-write support only after independent security review, exact operation-bound #1011 authorization, and provider-side permissions are proven.
7. Add GitLab adapter only after its own permission model, API behavior, and test environment are independently qualified.
8. Add a workflow binding only after the real invocation, permission source, authorization decision, and fresh verification path are tested on exact commit heads.

Promotion to `operational` requires implementation, deterministic tests, security review, a real least-privilege provider connection, operation-bound authorization, independently verified provider read-back, and an actual workflow binding. Registry presence or passing offline tests alone never establishes operational capability.

## Current status

- Lifecycle: `pending`.
- Safety class: `protected_mutation` candidate, with discovery/audit/plan/validate/verify modes separately constrained to no-write behavior.
- Implementation: offline deterministic core and unit tests are present on this feature branch; no network transport or live provider adapter exists.
- GitHub adapter: not implemented or permission-qualified; discovery reports unavailable.
- GitLab adapter: not implemented.
- Workflow binding: missing; offline tests do not constitute an operational provider binding.
- Live provider changes: none.
- Full Pipeline membership: not claimed.

The feature branch now includes an offline core for deterministic snapshot normalization, allow-listed planning, plan-bound authorization validation, and read-only modes. It deliberately has no network client; `apply` is hard-disabled and provider discovery reports both adapters unavailable. The immediate purpose remains to establish the architecture and contract so FSA can later obtain and use a properly permissioned administrative Git-platform connection without confusing application permissions, connector capabilities, user authorization, and verified provider state.
