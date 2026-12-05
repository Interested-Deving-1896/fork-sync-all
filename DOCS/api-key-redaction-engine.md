# API-Key Redaction Engine

The offline core is implemented in \`scripts/api_key_redaction.py\`. It provides text and recursive structured-data redaction, environment-value matching, provider token patterns, authorization-header handling, credential URLs, signed URL parameters, JWT-like values, and PEM private-key blocks.

## Contract

- Input is bounded by a configurable byte limit.
- Structured fields whose names indicate credentials have their values replaced.
- The output is a sanitized derivative; the input object is not mutated.
- \`safe_mode\` replaces detected values with \`[OMITTED]\` rather than retaining a redaction marker.
- A size-limit failure returns an omission marker, never the original content.
- Reports contain rule counts and scanner limitations, never the original secret values.
- The report explicitly does not claim that a clean scan proves the absence of secrets.

## Integration boundary

This is the reusable core, not yet a claim that every FSA persistence, logging, support-bundle, artifact, or exchange path invokes it. Existing support-bundle redaction remains in place until its call sites are migrated and regression-tested against this shared implementation. Do not mark the engine operational or register it until the canonical #1168 manifest and #1175 workflow binding are available and exact-head integration evidence exists.

Run focused tests with:

\`\`\`sh
python3 -m pytest -q tests/test_api_key_redaction.py
\`\`\`
