# Agnostic Free-Form Production Inputs/Output Engine (AFPIO)

AFPIO establishes an offline-first, provider-neutral boundary for flexible input
payloads. The initial slice validates a versioned JSON envelope, enforces
resource bounds, removes secret-like object fields from a derivative, computes
a deterministic SHA-256 digest, and emits a normalized result.

## Initial CLI

```sh
python scripts/afpio.py input-envelope.json --output normalized-input.json
python scripts/afpio.py input-envelope.json --emit-output --output-id afpio-output-0001 --output generated-output.json
```

The input contract is defined in `schema/afpio-input.schema.json`. Required
fields are schema version, stable input ID, content type, origin, trust label,
and payload. Payloads may be JSON-compatible scalar, object, array, or string
values. The implementation does not execute payloads, interpret embedded
instructions, fetch source references, or invoke provider APIs.

## Trust and redaction

All inputs are untrusted by default. A caller-supplied `verified` label is
metadata, not proof; consumers must independently validate the payload for
their own domain. The current redactor omits object properties whose names
look secret-bearing. It cannot guarantee detection of secrets embedded in
ordinary text or innocuously named fields; this limitation is not represented
as a clean security scan. Production integration must reuse the canonical
redaction engine and its coverage contract before persistence or transfer.

## Output envelope foundation

The output contract is defined in `schema/afpio-output.schema.json`. The
offline `build_output` function creates deterministic, content-addressed
output envelopes linked to their normalized input IDs. It preserves
correlation/idempotency metadata, applies the same conservative key-based
redaction, and explicitly records that delivery was not attempted and no
external delivery or mutation occurred.

The local builder accepts only `generated`, `transformed`, `partial`, and
`failed` states. It deliberately rejects `verified`, `published`,
`delivered`, and `consumed`: those states require evidence from their owning
verification or delivery systems. The schema reserves those lifecycle states
and requires delivery receipts for published/delivered/consumed records;
schema presence is not permission to claim those states.

## Deliberate limits

This first slice is local and offline. It does not deliver outputs to external
destinations, stream, dispatch workflows, authorize operations, mutate
providers, or establish operational registry status. Source and schema
references are opaque metadata; they are never dereferenced. Output delivery
and acceptance must be verified by the owning adapter. The engine remains
pending under issue #1437 until canonical registry ownership, integration,
tests, workflow bindings, and exact-revision evidence are complete.


## Envelope consistency hardening

The runtime validator rejects unknown top-level envelope fields to match the input JSON Schema additionalProperties=false rule. Optional encoding is bounded and type-checked. Metadata is recursively resource-bounded and passed through the same conservative key-name omission used for payload objects before it is returned. This is still not the canonical API-Key Redaction Engine: free-form text and innocuously named secret values remain outside the offline key-name detector coverage and must be handled by the canonical redaction owner before persistence or transfer.
