# Execution-Bound Commit Write Coordinator

This module is the guarded-write boundary for the Commit Lifecycle Engine. It is a coordinator contract, **not** an authorization engine and **not** a live forge writer.

## Authority model

The canonical Global Authorization Gate / Execution Boundary Engine defined by #1011 remains the sole policy decision point. The coordinator has no fallback policy, token minting, allowlist-based self-authorization, or local bypass. Its `ExecutionBoundaryGate` adapter must validate and consume a one-time decision bound to the exact canonical plan digest, caller, provider/host, repository, branch, mutation class, expected parent SHA, tree SHA, operation ID, idempotency key, and expiry.

The adapter must reject replay, expiry, plan drift, scope mismatch, unknown capability, incomplete context, and revoked authorization. The gate must make its own decision using canonical policy and global deferrals; this module must not duplicate those rules.

## Lifecycle

1. Validate a strict versioned plan. Unknown fields are rejected.
2. Compute a deterministic SHA-256 digest over canonical JSON.
3. In dry-run mode (the default), return the plan and digest without touching a provider or gate.
4. For execution, require explicit injected gate, provider, and decision adapters.
5. Read the target branch head and compare it to the exact expected parent SHA.
6. Ask the canonical gate to validate and consume the decision for the exact plan.
7. Re-read the branch head after authorization to close the preflight/authorization race.
8. Call the provider adapter. Its implementation must use expected-parent compare-and-swap for the ref update; force updates are not part of this contract.
9. Read the commit and target ref back independently. Verify commit SHA, tree SHA, parent SHA, branch and resulting ref head.
10. Report `verified` only after all postconditions match. Provider acceptance alone is not success.

The provider adapter must treat duplicate idempotency keys as the same operation, never blindly repeat an ambiguous write, and expose uncertain/partial outcomes as blocked or unknown. A failed ref CAS may leave an unreachable commit object; it must never move the branch to a different parent.

## Current implementation boundary

- The CLI can validate a plan and emit a dry-run report.
- Execution requires adapters injected by a trusted host; the CLI intentionally supplies none and therefore cannot perform a write.
- Offline tests use fake gate/provider adapters only.
- No GitHub/GitLab commit, ref, branch, push, workflow, merge, settings, secret, deployment, or downstream mirror mutation is implemented or invoked here.

## Tests

```sh
python3 -m unittest tests.test_commit_write_coordinator -v
python3 -m scripts.commit_write_coordinator --plan plan.json
```

The coordinator is not ready for live use until the canonical gate adapter, provider CAS semantics, idempotency persistence, audit journal, and end-to-end writer-graph enforcement are integrated and independently verified.
