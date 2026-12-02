# Auditable Open Public Transparency Engine

The FSA engine provides a privacy-aware, auditable event-recording contract for
FSA operations. It is paired with the provider-neutral engine in
[UAAPI](https://github.com/Interested-Deving-1896/unified-agnostic-api).

## Responsibilities

- UAAPI: event/record schemas, normalization rules, digest verification, and
  provider-neutral conformance tests.
- FSA: canonical event sources, actor and repository identity, policy and
  approval, retention, access controls, publication destinations, and audit
  reporting.

## Initial implementation

The current FSA slice is offline and read-only. It accepts a supplied JSON event,
validates explicit disclosure classification, creates a canonical SHA-256 record
digest, and emits a public projection only when disclosure is explicitly
`public`. All other disclosure levels produce no public projection.

Run `bash fsa-api/core/adapters/transparency/normalize.sh` with one JSON event
on stdin. Add `--verify` to verify a normalized record digest.

## Not yet implemented

This engine does not yet collect events from GitHub/GitLab workflows, create an
append-only store, enforce signed approvals, provide trusted timestamps, publish
public reports, or expose an HTTP route. These require source-specific evidence
fixtures, verified authentication/authorization, retention and redaction policy,
and a separate reviewed publication workflow. Hashes alone are not proof of
authenticity or immutability.
