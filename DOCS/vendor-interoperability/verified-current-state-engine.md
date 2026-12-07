# Agnostic Verified Current State Engine — initial contract proposal

**Status:** pending review; offline evaluator only. This proposal is not a canonical registry entry and does not claim live provider support.

## Ownership

FSA owns the provider-neutral current-state semantics and provider observation orchestration. The existing operation/evidence layer remains the evidence and operation-identity authority. UAAPI consumes the pinned FSA contract; it must not create a second state vocabulary or evidence store. Engine registration and workflow binding remain governed by FSA #1168 and #1175 and the versioned registry proposal in PR #1250.

## Result vocabulary

- `verified_current`: fresh, complete, exact-revision observation matches declared expected state and every required postcondition has independent evidence.
- `verified_drift`: fresh, complete, exact-revision authoritative observation differs from expected state.
- `stale`: observation exceeds the caller's explicit freshness policy.
- `partial`: required coverage is incomplete.
- `inconclusive`: evidence, revision match, or independent postcondition proof is insufficient.
- `unknown`: observation exists but cannot be interpreted safely.
- `inaccessible`: authoritative read was denied or unavailable.
- `unsupported`: provider/resource/check is not supported.
- `conflicting`: authoritative sources disagree.
- `not_observed`: no observation was supplied.

No result is reduced to a boolean. Precedence is fail-closed: unsupported/access denied/conflict/unknown/freshness/coverage gates run before state comparison or a positive claim.

## Offline core

`scripts/verified_current_state.py` accepts an explicit request, normalized observation, freshness policy, and evaluation timestamp. It never reads the wall clock, accesses a provider, loads credentials, or mutates external state. The same inputs produce the same result. Positive verification requires:
1. complete coverage of the requested scope;
2. an explicit exact-revision match;
3. nonempty evidence references;
4. expected and observed state equality; and
5. one or more independently verified, satisfied postconditions, each with its own evidence reference.

The evaluator does not authenticate evidence references itself. The future evidence verifier must resolve them through the existing canonical evidence authority before this result can be treated as operational proof. The current implementation is an offline contract evaluator, not a live verifier.

## Freshness and completeness

Freshness is caller-policy-driven through `max_age_seconds`; there is no global fixed TTL. Missing/invalid timestamps produce `unknown`; future timestamps produce `inconclusive`. Incomplete coverage produces `partial`, never a clean result.

## Files

- `schema/verified-current-state.schema.json` — proposed Draft 2020-12 snapshot schema.
- `scripts/verified_current_state.py` — deterministic standard-library-only evaluator.
- `tests/test_verified_current_state.py` — offline fixtures for state vocabulary and fail-closed behavior.

## Deliberate exclusions

No GitHub/GitLab calls, credential handling, workflow dispatch, branch/ref mutation, merge, deployment, repository settings changes, secret changes, remediation, mirror writes, or downstream propagation. Do not register this capability as operational until canonical registry ownership, real workflow/entrypoint binding, provider adapter conformance, and exact-head CI evidence are accepted.
