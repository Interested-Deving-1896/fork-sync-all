# PR/MR Operator Assistance — Threat and Privacy Review

## Trust boundary
The evaluator consumes caller-supplied observations and fixtures. It has no network client, provider credentials, workflow dispatcher, or writer interface. Inputs are untrusted and must retain provider, repository/request identity, refs, immutable SHAs, timestamps, pagination status, and provenance.

## Fail-closed behavior
- Missing, stale, inaccessible, contradictory, or incomplete evidence remains unknown/stale.
- A generic behind count cannot establish update_required; repository policy and SHA-matched provider comparison evidence are both required.
- Actionability requires a verified existing update route. The route is a handoff only and is never invoked.
- Merge readiness is independent from update requirement and requires every readiness dimension to be explicitly positive.
- Human satisfaction requires authoritative completion evidence; waivers require explicit authoritative evidence. Conflicting duplicate observations become unknown.

## Privacy
Secret-like object keys and secret assignments embedded in text are redacted before report output. The tool never reads credential stores, requests secret values, or emits them as instructions. Integrations should pass opaque references only. Role attribution must come from authoritative evidence; otherwise it remains unknown.

## Non-goals
No approvals, reviewer changes, metadata writes, branch updates, rebases, pushes, merges, queue actions, environment approvals, settings changes, dispatches, releases, deployments, mirror writes, or production activation. #1011 remains the sole authorization authority; #1168/#1175 registration and binding are separate lifecycle gates. This implementation remains pending, unregistered, and unbound.

## Residual risks
This is an offline evaluator, not a provider adapter. It cannot independently prove pagination completeness, policy correctness, route availability, evidence freshness, or human authority. Callers must establish and bind these facts to immutable evidence. Exact-revision CI and schema validation remain required before operational use.
