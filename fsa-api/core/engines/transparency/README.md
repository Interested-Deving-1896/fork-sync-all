# Auditable Open Public Transparency Engine (FSA)

FSA owns the canonical audit scope, identity and authority mapping, disclosure
approval, retention policy, and any future publication destinations. UAAPI owns
the reusable event and normalized-record contract.

## Current operations

Run locally from the repository root:

```bash
printf '%s\n' '{"event_id":"run:123","occurred_at":"2026-12-02T16:00:00Z","event_type":"workflow.completed","actor":{"type":"automation","ref":"github-actions"},"scope":{"type":"repository","ref":"owner/project"},"outcome":"success","disclosure":"restricted"}' \
  | bash fsa-api/core/adapters/transparency/normalize.sh
```

Verify a previously normalized record:

```bash
cat record.json | bash fsa-api/core/adapters/transparency/normalize.sh --verify
```

## Safety and limitations

- FSA policy recommends restricted disclosure by default; the normalizer rejects a missing classification, and callers must explicitly supply
  `disclosure: public` before a public projection is produced.
- Only allowlisted metadata enters the public projection. Internal actor references are excluded; supply a separately approved `actor.public_ref` alias if public attribution is appropriate. Unrecognized top-level
  input fields are withheld.
- SHA-256 digests detect changes to normalized records; they are not signatures,
  trusted timestamps, proof of identity, or immutable storage.
- No event collection, persistence, retention/deletion, publication, signing,
  provider API access, or public HTTP route is enabled.
- Do not pass credentials, tokens, private payloads, personal data, or security
  sensitive operational details as event metadata.
- The implementation is a consumer-side compatibility slice pending the
  review-based pinned UAAPI sync; keep parity tests in place until that sync is
  completed.
