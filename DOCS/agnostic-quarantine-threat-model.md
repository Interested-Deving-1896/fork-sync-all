# Agnostic Quarantine Threat Model

## Scope

This model covers the offline assessment, plan, authorization-input validation, and report-only monitoring code in #1566. It does not describe or authorize a provider writer, credential use, live quarantine, or release.

## Assets

- Exact subject identity and immutable revision.
- Provider capability snapshots and policy versions.
- Evidence references and SHA-256 digests.
- Plan identity, authorization evidence references, review state, and audit output.
- Confidentiality of credential material and private operational metadata.

## Trust boundaries and threats

| Boundary | Threat | Required control |
|---|---|---|
| Subject/evidence intake | Forged, malformed, stale, future-dated, or revision-mismatched evidence | Strict typed validation; SHA-256 format; exact revision binding; freshness checks; fail closed |
| Provider capability input | Claimed controls are unsupported or capability data is stale | Require explicit revision-pinned capability snapshot; missing controls block planning |
| Policy/plan generation | Nondeterministic plan or hidden policy drift | Canonical JSON digest; stable sorting; policy ID/version and exact plan binding |
| Authorization handoff | Self-authorization, replay, wrong-target authorization, expired approval | #1011 remains sole authority; exact plan/subject/operation/control binding; one-time operation identity; expiry and precondition checks |
| Future writer boundary | Time-of-check/time-of-use drift or bypass of global deferrals | No writer exists in this implementation; any future writer must re-resolve #1011 immediately before #1240 execution |
| State observation | Partial isolation represented as complete; stale or contradictory read-back | Independent read-back of every required control; partial/unknown states remain blocked |
| Release lifecycle | Expiry or review deadline triggers unsafe release | Proposal-only eligibility; separate exact #1011 release authorization; independent verification |
| Logs, fixtures, artifacts | Secret/token/private-key/signed-URL disclosure | References only; never collect or serialize credential values; redact at existing shared boundaries |

## Abuse cases covered by offline tests

- Missing, unverified, stale, future-dated, and revision-mismatched evidence.
- Unknown classifications and provider controls.
- Missing subject revision and empty control sets.
- Missing, expired, or wrong-target authorization input.
- Partial quarantine and overdue review.
- No automatic release and no provider writer.
- Malformed evidence digest type.

## Explicit residual risks

- The offline module cannot authenticate that an authorization object genuinely originated from #1011; it validates structure and exact bindings only.
- No provider adapter, writer-boundary policy recheck, independent provider read-back, durable idempotency store, or append-only evidence journal is implemented.
- Provider capability snapshots and evidence provenance are supplied as inputs; this module does not fetch or independently attest them.
- JSON Schema format enforcement depends on the consuming validator's format-checking configuration.
- No live security effectiveness or operational readiness is claimed.

## Required controls before any future execution

1. Independently authenticate the #1011 decision and verify its exact operation scope.
2. Recheck policy, plan digest, subject revision, provider capability snapshot, expiry, and idempotency at the #1240 writer boundary.
3. Use only existing provider adapters and protected credential references.
4. Verify all postconditions through independent read-back; report partial outcomes honestly.
5. Require a separate #1011 authorization for release and verify release independently.
6. Obtain #1168 registry and #1175 workflow-binding review before any registration or activation.
