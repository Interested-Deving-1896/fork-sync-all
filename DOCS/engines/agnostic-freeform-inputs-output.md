# Agnostic Free-Form Production Inputs/Output Engine (AFPIO)

AFPIO establishes an offline-first, provider-neutral boundary for flexible input
payloads. The initial slice validates a versioned JSON envelope, enforces
resource bounds, removes secret-like object fields from a derivative, computes
a deterministic SHA-256 digest, and emits a normalized result.

## Initial CLI

\`\`\`sh
python scripts/afpio.py input-envelope.json --output normalized-output.json
\`\`\`

The input contract is defined in \`schema/afpio-input.schema.json\`. Required
fields are schema version, stable input ID, content type, origin, trust label,
and payload. Payloads may be JSON-compatible scalar, object, array, or string
values. The implementation does not execute payloads, interpret embedded
instructions, fetch source references, or invoke provider APIs.

## Trust and redaction

All inputs are untrusted by default. A caller-supplied \`verified\` label is
metadata, not proof; consumers must independently validate the payload for
their own domain. The current redactor omits object properties whose names
look secret-bearing. It cannot guarantee detection of secrets embedded in
ordinary text or innocuously named fields; this limitation is not represented
as a clean security scan. Production integration must reuse the canonical
redaction engine and its coverage contract before persistence or transfer.

## Deliberate limits

This first slice is local and offline. It does not deliver outputs to external
destinations, execute transformations beyond safe normalization, stream,
dispatch workflows, authorize operations, mutate providers, or establish
operational registry status. Source and schema references are opaque metadata;
they are never dereferenced. Output delivery and acceptance must be verified
by the owning adapter. The engine remains pending under issue #1437 until
canonical registry ownership, integration, tests, workflow bindings, and
exact-revision evidence are complete.
