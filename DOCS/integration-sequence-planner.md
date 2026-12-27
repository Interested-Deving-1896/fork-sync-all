# Integration & Activation Sequence planner

## Ownership

This is the deterministic sequencing/readiness implementation slice for #1049. It is not a second registry, scheduler, dispatcher, lifecycle engine, mutation engine, authorization authority, provider adapter, or evidence journal.

| Responsibility | Owner | Planner boundary |
|---|---|---|
| Canonical engine/capability manifest | #1168 | Consume component descriptors; do not register or invent engines |
| Engine-to-workflow bindings | #1175 | Consume accepted bindings; this planner creates none |
| Integration dependency sequencing/readiness | #1049 | Build deterministic dependency waves and blockers |
| Overall discover/plan/authorize/execute/verify/reconcile lifecycle | #962 | Compose the plan; planner does not execute |
| Global authorization | #1011 | Sole authorization authority |
| Mutation plan and writer lifecycle | #1240 | Own any eventual mutation plan and execution |
| Enforcement and independent verification policy | #1326 | Define trust and writer-boundary requirements |
| Provider adapters/contracts | Domain adapter owners | Supply exact provider capability and revision evidence |

## Input contract

The offline input is versioned and contains a policy revision plus component descriptors. Each component has a stable ID, immutable revision, dependency IDs, declared contract versions, required contract versions, and readiness state. A component can be ready only when its readiness evidence references are non-empty and its evidence source revision exactly matches the component revision.

Contract compatibility is exact-version matching against the declared contracts of direct dependencies. Missing or conflicting providers block the plan. No implicit semver coercion, inferred capabilities, guessed owners, or silent fallback is performed. Canonical manifest and evidence producers remain upstream owners.

## Planning behavior

The planner validates descriptors, rejects duplicate IDs/dependencies and malformed readiness, checks missing dependencies and contract-version mismatches, and uses deterministic Kahn layers to produce safe parallel waves. Cycles and unresolved dependency chains block the plan. Every identified component remains in the output, including cycle members whose wave is explicitly null; no component silently disappears from a blocked plan.

Every result, including malformed-input and blocked results, follows the versioned output envelope. The schema permits an absent plan digest only when validation cannot establish a valid input plan. A blocked dependency/readiness plan still receives a deterministic digest. Schema tests cover successful, blocked, cycle, and malformed-input results.

The plan includes distinct, untouched lifecycle gates for source integration, runtime deployment, workflow activation, writer activation, and downstream propagation. These are not inferred from one another. Planning reports ready_to_validate only; it never reports integrated, activated, deployed, enabled, or propagated.

## Safety

- Offline and read-only. No provider calls, credentials, workflow dispatch, network, writes, merges, deployment, activation, or mirror propagation.
- ready_to_validate is not authorization, approval, execution readiness, or operational status.
- Unknown/blocked readiness, missing dependencies, incompatible contracts, malformed evidence references, and cycles block progression.
- No timestamps enter plan identity; exact same normalized inputs yield the same digest.
- #1011 remains the sole authorization authority. Any future operation must use #1240 and the actual owning writer, with independent #1326 coverage.
- No workflow binding or Full Pipeline membership is claimed. #1175 must accept real entrypoints and controls separately.

## Validation boundary

The tests are offline fixtures. They demonstrate deterministic planning and fail-closed behavior, not live provider discovery, authenticated evidence collection, runtime integration, workflow operation, or disposable-resource acceptance. A real end-to-end sequence still requires canonical registry acceptance (#1168), actual bindings (#1175), authenticated provider observations, #962 lifecycle composition, and separately authorized disposable-resource testing.
