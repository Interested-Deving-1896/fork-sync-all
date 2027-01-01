# Cross-platform enforcement model for FSA #1011

**Authority:** FSA Global Authorization Gate, issue #1011  
**Status:** design addendum; no new writer or provider activation is enabled here.

## Decision

Apply #1011 uniformly to every FSA operation that crosses Git platforms. GitHub and GitLab are not separate authorization domains inside FSA. They are provider-specific execution surfaces that must enforce one FSA policy decision. The same rule applies to Gitea, Forgejo, Codeberg, Gerrit, and future adapters when enabled.

This is an enforcement rule for the existing Global Authorization Gate, not a proposal for another gate, orchestrator, provider registry, or authorization engine. The policy scope is repository-wide: it applies to every FSA mutation and privileged dispatch path, not only MPEF or vendor interoperability. Git-platform operations are the cross-platform focus of this addendum; other writer classes (repository settings, credentials, releases, artifacts, deployments, and local execution) remain subject to the same #1011 authority through their respective adapters.

## Reuse existing FSA ownership

- **#1011 Global Authorization Gate:** sole policy decision point; default-deny and operation-bound authorization.
- **#962 Self-Operation / Orchestration:** owns discover -> plan -> authorize -> execute -> verify -> reconcile/report. It cannot authorize its own stages.
- **#1046 Forge Automation Bridge:** owns provider-specific GitHub/GitLab execution adapters. Adapters enforce the FSA decision but do not issue or broaden it.
- **#1136 Common Dispatch-Policy Integration:** routes every dispatch path through the same decision point; it is not a second policy authority.
- **#1168 Engine Registry:** remains the only canonical engine registry.
- **#1175 Workflow Binding:** owns workflow-to-engine bindings.
- **#1223 PR/MR interoperability:** preserves provider-specific PR/MR semantics.
- **#1237/#1240 operation identity and mutation lifecycle:** preserve stable operation identity, evidence, expected-old state, and postcondition verification.

For vendor operations, reuse the existing `schema/vendor-operation.schema.json`, vendor evidence contract, and ownership/layout bindings. Do not create a competing operation, provider, credential, workflow, or mutation registry. The FSA vendor operation schema is the canonical operation-intent contract; an MPEF authorization projection is subordinate and must be reconciled to it before enforcement is implemented.

## Authorization binding

A policy decision must bind to the exact immutable operation intent, including:

- unique operation and idempotency identity, correlation ID, requesting subsystem, and actor;
- provider type and canonical host for each endpoint;
- owner/group/project/repository and exact source and destination refs;
- expected source and destination object IDs, including expected-old values for writes;
- direction (source-to-destination is not destination-to-source);
- exact action and mutation class (read, branch/ref write, PR/MR write, merge, settings, credentials, release, deployment, or mirror propagation);
- path/object scope, workflow/dispatch identity and exact inputs where relevant;
- credential class/reference (never secret material);
- immutable plan/input digest, policy version, decision ID, issue/expiry, and audit evidence.

Any drift in these values invalidates the decision. Provider IDs, permissions, workflow inputs, environment approvals, or possession of a credential do not independently authorize an operation.

## Mandatory adapter behavior

1. Deny when authorization is missing, malformed, stale, expired, unverifiable, contradictory, ambiguous, or outside scope.
2. Re-evaluate at the actual writer boundary immediately before each mutation, not only at planning or dispatch time.
3. Route all entry points through the same gate: GitHub Actions, GitLab CI, reusable workflows, CLI, SDK, API, webhooks, scheduled jobs, retries, recovery paths, and child processes.
4. Preserve dry-run dominance. A force flag, provider permission, workflow input, retry, or legacy environment variable cannot override dry-run or a denied decision.
5. Do not infer cross-platform authority. A GitHub source read does not authorize a GitLab destination write; a GitHub decision cannot be replayed on GitLab; reverse direction requires a new decision.
6. Enforce provider-specific allowlists, least-privilege credentials, endpoint/redirect limits, rate limits, and response bounds in addition to the global decision.
7. Use one-time operation identity for writes. Retries must be idempotent and retain exact preconditions; plan drift requires a new decision.
8. Read back the provider result and verify the exact postcondition. Partial or ambiguous completion becomes a reconciliation blocker, not an automatic retry or guessed success.
9. Emit a redacted evidence record correlating decision, operation, provider request/run, expected state, result, and verification.

## Platform mapping

| Concern | GitHub adapter | GitLab adapter | Shared FSA rule |
|---|---|---|---|
| Identity | owner/repository, workflow/run, ref/SHA | namespace/project, pipeline/job, ref/SHA | Canonical host and repository identity are explicit. |
| Dispatch | Actions workflow/event/input | CI pipeline/job/trigger | Exact workflow/job and inputs are operation-bound. |
| Permissions | token/app permissions and workflow permissions | token/project/group permissions and job context | Provider permissions are defense in depth, not the FSA decision. |
| Ref writes | Git refs/contents API | Repository branches/tags/commits API | Expected-old object and exact target ref required. |
| PR/MR actions | pull request API and branch protections | merge request API and approval rules | Keep native semantics; no flattening to a generic boolean. |
| Verification | commit/ref/check/run readback | commit/ref/pipeline/job readback | Verify exact postcondition and record evidence. |

A provider adapter may deny an operation that the global policy would otherwise allow because the provider cannot safely implement the requested semantics. It must never broaden an allow decision.

## MPEF boundary

FSA-MPEF remains a provider-neutral analysis and review-planning component. It can identify parity, evidence gaps, and human-review recommendations. It cannot issue authorization, choose a canonical winner, execute a plan, or convert a parity result into a provider write. FSA supplies policy decisions; provider adapters enforce them. A schema-valid decision is not authenticated merely because it passes JSON Schema validation.

## Delivery sequence

1. Complete the offline cross-platform decision contract and reconcile it with FSA's existing vendor operation/evidence schemas.
2. Audit all GitHub and GitLab writer/dispatch paths against #1011; classify bypasses and missing enforcement without executing them.
3. Implement a shared policy-decision interface in the existing #1011 ownership boundary; do not duplicate the gate.
4. Add negative, adversarial, cross-platform tests for absent/stale/expired/mismatched/replayed/broadened decisions, direction reversal, provider/repository/ref/head/plan drift, duplicate delivery, retries, and partial completion.
5. Bind #1046 adapters and #1136 dispatch integration to that interface, with exact-head CI and independent security review.
6. Only after separate operation-bound authorization, conduct controlled read-only provider verification; writer activation and mirror propagation remain separately gated.

## Explicit non-authorization

This document authorizes no live workflow dispatch, provider API call, credential access, settings/protection change, merge/auto-merge, repository/ref write, mirror propagation, release, deployment, production activation, or downstream update. It is a design/contract addendum only. All existing #1011 restrictions remain in force.
