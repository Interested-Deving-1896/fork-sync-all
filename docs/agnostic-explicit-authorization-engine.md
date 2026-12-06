# Agnostic Explicit Authorization Request & Evidence Engine

## Purpose

Prepare complete, deterministic authorization requests for the existing Global Authorization Gate (#1011), and validate opaque decision references returned by that authority. The requested public capability name is **Agnostic Explicit Authorization Engine**; this implementation uses the more precise internal name **Authorization Request & Evidence Engine**.

## Authority and ownership

- #1011 is the sole grant/deny authority. This component cannot issue a decision.
- #1240 owns mutation plans and execution; every actual writer must re-check #1011 at the writer boundary.
- #1237/#1248 own operation identity, evidence and verification contracts.
- #962 owns the top-level lifecycle.
- #1168 is the sole engine registry; #1175 owns workflow bindings.
- #1326/#1352 own enforcement and writer-boundary assurance.

## Request binding

A request pins request and operation IDs, target, operation, ref, input digest, immutable plan digest, mutation class, credential class, precondition digest, expiry and non-empty exact scope. Canonical JSON serialization produces a stable SHA-256 request digest.

## Evidence validation

A decision reference must match the prepared request exactly and be marked approved by the external authority. An injected verifier is required to validate authenticity, revocation and replay/one-time status; this module does not implement cryptography or infer those properties. Missing verifier/evidence, mismatched bindings, invalid status, stale expiry or verifier failure blocks.

Even a verified reference is only evidence. The result deliberately keeps `permission_granted=false` and `writer_allowed=false`; every real writer must obtain a fresh #1011 decision at its own boundary.

## Safety

The implementation is standard-library/offline-only. It performs no network access, credential access, provider reads/writes, dispatch, signing, receipt issuance or mutation. Fixtures and fake verifiers cannot confer authority. No registry entry or workflow binding is added.
