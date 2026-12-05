# FSA Vendor Integrity Engines

**Status:** first read-only implementation; fixture-driven analysis only. No live
provider adapters or transfer execution are enabled.

## Engine responsibilities

| Engine | Implemented behavior |
|---|---|
| Provenance Engine | Emits a normalized record for each observed object, including provider, canonical identity, origin, digest, parent origins, and operation ID |
| Origin-Chain Engine | Builds parent-origin edges and detects cycles |
| Echo-Loop Engine | Flags operation IDs or idempotency keys repeated across providers |
| Comparison(s) Engine | Groups observations by canonical identity and compares SHA-256 digests |
| Reconciliation & Conflict Reporting Engine | Reports divergent digests and the declared authoritative provider; never selects a winner or mutates data |

These are five logical engines exposed through one shared, deterministic command.
This avoids five independent parsers and inconsistent interpretations of
identity, ancestry, or operation metadata.

## Input and execution

The input is a captured JSON snapshot described by
`schema/vendor-integrity-snapshot.schema.json`. Example:
`config/vendor-integrity.example.json`.

Run locally:

```sh
python3 scripts/vendor-integrity.py config/vendor-integrity.example.json
```

The command is standard-library-only and offline. It does not call GitHub,
GitLab, or any other provider; it does not retrieve credentials; it does not
write repositories; and it always emits `execution_enabled: false`.

## Typed SHA-256 contract

New observations may carry a `digest_record` validated against the shared
UAAPI contract mirrored at `fsa-api/uaa/lib/content_digest.py` and
`fsa-api/uaa/schema/content-digest.schema.json`. JSON Schema consumers must
resolve the snapshot schema's relative reference against this local mirrored
schema; no network schema fetch is required. The record explicitly binds
algorithm, encoding, scope, canonicalization version, subject, value, and
optional byte size. When supplied, its value must match the snapshot's
existing `digest` field. The report marks observations without this record as
`legacy_untyped_sha256`; they remain readable for compatibility but are not
silently upgraded or treated as fully typed evidence.

The shared implementation is sourced from UAAPI's
`feat/sha256-content-integrity-contract` review branch. This is a vendored
consumer copy pending review-based sync, not a second digest implementation.

## Interpretation and safety

- A repeated operation ID or idempotency key across providers is a signal for
  investigation, not proof of a loop. Shared operation metadata may be valid.
- Origin-chain cycle detection is limited to the parent-origin graph present in
  the supplied snapshot. Missing ancestry cannot be inferred.
- Digest disagreement creates a `needs_review` conflict. Authority metadata is
  reported as context only; no automatic source-wins or timestamp-wins behavior.
- The report is only as trustworthy as its input. Provider adapters, signed
  attestations, freshness checks, pagination completeness, and durable audit
  storage are future work.
- This implementation does not establish that any real mirror is synchronized.

## Next integration stages

1. Add read-only GitHub and GitLab snapshot collectors with explicit pagination,
   endpoint allowlists, and redacted evidence.
2. Validate provenance attestations and artifact signatures where available.
3. Add durable idempotency/checkpoint storage and distinguish legitimate
   fan-out from actual return-to-origin echo loops.
4. Connect reconciliation output to status checks and approval workflows.
5. Add controlled mutation only after separate authorization, policy review,
   dry-run parity, rollback, and end-to-end tests.
