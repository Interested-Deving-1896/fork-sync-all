# Exact-Scope Authorization Binding

**Tracking:** [#1240 Mutations Engine](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1240)  
**Decision authority:** [#1011 Global Authorization Gate](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011)

## Purpose

This slice defines and checks the structural binding between an immutable #1240 operation plan and a decision issued by #1011. It supports the Exact-Scope Authorization capability without creating a second policy authority.

The checker compares operation identity, plan digest, requester, provider/instance, exact target set, operation, input digest, source revision, credential class, allowed side effects, and validity window. Any mismatch fails closed.

## Strict limitation

A structurally matching document is reported as `matched_unverified_authority`, never as an authenticated approval. The checker does not verify a signature or trusted transport, authenticate the issuer, consult replay/idempotency storage, persist a nonce, inspect provider state, call a provider, or authorize execution. It always emits:

- `authority_authentication: not_performed`
- `replay_check: not_performed`
- `execution_permitted: false`
- `protected_action_permitted: false`

A production integration must authenticate the #1011 decision through a trusted boundary and enforce one-time use/replay protection immediately before the actual writer. The execution/dispatch engine may consume only that authenticated decision bound to the unchanged immutable plan; it cannot create or widen the decision.

## Relationship to the four requested capabilities

- **Audit/Design Scope:** #1011 owns the global scope classification; this checker consumes no scope authority and cannot change it.
- **Exact-Scope Authorization:** this slice checks the decision-to-plan binding; #1011 remains the only decision authority, and #1240 owns the immutable plan.
- **Authorize Live Workflow Execution:** #1136/#1340/#1352 own dispatch and writer-boundary integration. A matching binding is not dispatch permission.
- **Live Acceptance:** #962 owns lifecycle acceptance and independent readback, reusing #1059/#1060. This checker performs no postflight verification.

## Validation

Run `python3 scripts/validate-exact-scope-authorization.py <document.json>` for an offline structural check. Tests cover plan drift, wrong target/operation/authority, denial, expiry, future-issued decisions, decision expiry beyond plan expiry, nonce shape, redaction, duplicate side effects, and the invariant that execution is never permitted.
