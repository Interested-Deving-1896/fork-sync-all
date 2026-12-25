# FSA Production Assurance and Lifecycle Orchestration

Related issue: [#1272](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1272)
Lifecycle owner: [#962](https://github.com/Interested-Deving-1896/fork-sync-all/issues/962)
Authorization/enforcement owner: [#1011](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011)
Policy foundation: [#1254](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1254)

## Architecture decision

The requested pinned-action checks, protected-operation controls, production enforcement, production-enforcement consideration, complete lifecycle orchestration, evidence readiness, assessment, and provider integrations are coordinated capabilities of the existing Engineering Assurance / Self-Operation architecture. They are not eight independent authorities.

- #962 remains the top-level self-operation lifecycle orchestrator for discover, plan, authorize, execute, verify, reconcile, and report. Extend its contracts and integration points; do not add a competing scheduler or lifecycle journal.
- #1240 owns the provider-neutral mutation lifecycle, immutable mutation plans, execution correlation, and partial-failure/compensation handling. It composes with #962 rather than replacing it.
- #1011 remains the sole Global Authorization Gate and owns protected-operation authorization and control-plane enforcement. Specialist writers must enforce the returned decision at their actual write boundary.
- #1254 remains the policy evaluator consumed by #1011. Policy matches and readiness reports are inputs, never independent authorization.
- Engineering Assurance (#1272/#1274) owns assessment artifacts, evidence contracts, readiness reports, reviewability, and coordination.
- Provider integrations are adapters owned by their provider/domain integration. They normalize observed capabilities and evidence but preserve differences and report unsupported operations honestly.

## Capability ownership

| Capability | Contract / behavior | Non-goals |
|---|---|---|
| Pinned-action checks | Inspect workflow uses references; accept immutable full commit SHAs or verified image digests; report mutable tags/branches, missing provenance, and expiring exceptions. | Do not rewrite workflows automatically, execute actions, or infer trust from a publisher name. |
| Protected operation | Carry target-bound operation intent, immutable plan digest, preconditions, approval/evidence references, and #1011 decision through to each writer. | No local allow override, force bypass, second gate, or self-authorization. |
| Production enforcement | Enforce the #1011 decision and provider-native protections at every protected writer boundary; unavailable enforcement blocks the write. | No broad production activation from a green assessment or this PR. |
| Considering production enforcement | Produce a read-only suitability assessment with prerequisites, coverage gaps, residual risks, rollback/recovery, and evidence freshness. | Cannot activate enforcement or change production configuration. |
| Complete lifecycle orchestration | Extend #962's existing lifecycle with correlated checkpoints and specialist engine calls; preserve partial, blocked, unsupported, ambiguous, and reconciled states. | No parallel scheduler, dispatcher, journal, or authorization authority. |
| Evidence readiness | Reuse the evidence evaluator and versioned evidence contracts; bind observations to exact commit, target, environment, policy revision, and freshness. | No provider status fabrication; skipped/pending/unavailable are not success. |
| Assessment | Produce structured architecture, security, supply-chain, regression, compatibility, operational, and production-readiness findings with assumptions and provenance. | Assessment is not approval or permission. |
| Provider integrations | Expose versioned provider capability descriptors and normalized observations with source IDs, timestamps, coverage, and explicit unsupported states. | No false GitHub/GitLab parity and no credential storage in evidence. |

## Protected-operation execution protocol

1. Build a deterministic operation plan with exact provider/instance, resource identity, action, target, ref, immutable plan digest, preconditions, postconditions, and expiry.
2. Collect current policy, required-check, provenance, approval, and provider-protection evidence.
3. Ask #1011 for the authorization decision. The decision must bind the exact plan and policy revision.
4. At the writer boundary, revalidate the decision, target, plan digest, expiry, caller/credential class, and provider-native branch/environment protections.
5. Execute only the authorized action through its owning adapter.
6. Independently read back postconditions through a separate read-only path; record ambiguous or partial outcomes honestly.
7. Reconcile only through a separately authorized, idempotent recovery plan.

A stale or mismatched decision, missing evidence, unavailable provider protection, unsupported capability, or ambiguous target blocks the operation. Authorization for one action does not imply permission for another action or downstream target.

## Production enforcement maturity

Keep three separate states:

- **Considering** — read-only assessment is in progress or complete; no enforcement change is enabled.
- **Ready for separately authorized activation** — evidence supports a proposed enforcement rollout, but activation still requires explicit approval, a target-bound plan, #1011 authorization, provider-native protections, and a rollback plan.
- **Enforced and independently verified** — the actual writer boundaries have been proven to reject unauthorized operations and allow only properly authorized operations; enforcement configuration and runtime state are read back independently.

Do not label a policy or workflow as enforced merely because a schema, unit test, CI job, or documentation exists. A green CI run is not production enforcement evidence.

## Pinned-action policy

- Reuse the existing Ratchet/pinned-workflow validation path; this capability adds normalized findings, revision-pinned evidence, and explicit exception handling rather than a duplicate pinning tool. The inspected Validate Config workflow also invokes scripts/validate-workflow-guards.py, whose Check 10 currently blocks external workflow uses references unless the ref is a full 40-character commit SHA (local actions are skipped). Ratchet itself is warning-only, but Check 10 is already a blocking validator. Its current contract does not yet model provenance, approved exceptions, or container-image digest references; align those semantics before broadening enforcement. First establish a complete baseline and preserve current blocking behavior.
- Require immutable full-length commit SHA references for GitHub Actions unless an explicit reviewed exception applies.
- For container actions, require immutable image digests; a tag alone is mutable.
- Preserve action identity, repository, path, ref, resolved commit/digest, source workflow commit, verification time, provenance/signature evidence, and exception metadata.
- Flag local actions separately; inspect their source at the workflow's exact commit rather than pretending they have a remote SHA pin.
- Reject malformed, abbreviated, branch, and tag references as unpinned.
- Exceptions must be path/action scoped, reasoned, owned, approved, and time-limited. Expiry returns the item to blocked/unpinned.
- Report only; automatic rewrite or dependency update requires a separate reviewed change.

## Provider adapter contract

Each adapter advertises provider/instance identity, adapter version, supported capability IDs, read/write classification, evidence sources, protection mechanisms, consistency/freshness guarantees, pagination/coverage, and unsupported reasons. Observations carry provider object IDs, immutable revisions where available, timestamps, source URLs/IDs, collector identity, and redaction state. Missing capabilities remain unsupported or unavailable; never infer parity from a shared interface.

GitHub and GitLab are initial adapters, not a promise of feature parity. Provider-native branch protection, required checks, protected environments, approval rules, and token scopes remain authoritative within their provider.

## Delivery and verification

1. Extend #1272/#1274 contracts and tests for pinned actions, lifecycle runs, production-enforcement assessment, and provider capability evidence.
2. Audit all workflow action references and all protected writer/dispatch paths read-only, recording exact baseline commit and coverage limits.
3. Implement offline fake-provider orchestration tests for success, denial, unsupported capability, stale plan, expired decision, failed read-back, partial execution, and recovery.
4. Integrate provider read-only evidence adapters; verify exact-head, pagination, provenance, and unsupported semantics.
5. Wire #1011 decisions into every protected writer boundary only after inventory and negative tests prove there is no bypass.
6. Assess production enforcement separately; activation requires its own target-bound authorization and independent verification.

Acceptance requires both positive and negative tests. In particular, prove that skipped checks, mutable action references, stale approvals, wrong target/commit, unavailable provider protections, and missing authorization all block. No production mutation or enforcement activation is part of this contract/schema phase.
