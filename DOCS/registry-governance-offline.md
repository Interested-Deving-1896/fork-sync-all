# Offline registry governance: ARIE and ARME

This document describes the provisional, offline implementation candidate in
\`scripts/registry_governance.py\`. It is not a canonical registry declaration,
provider adapter, workflow binding, or activation record.

## Boundaries

- **ARME** validates caller-supplied registry declarations, audits supplied
  observations, and emits deterministic lifecycle transition proposals.
- **ARIE** normalizes caller-supplied, revision-pinned snapshots using explicit
  \`source_id:record_id\` to canonical-ID mappings. It never guesses identity.
- #1168 remains the sole authority for the canonical FSA engine/capability
  registry. This implementation does not choose or publish its schema/path.
- Provider/domain repositories remain authoritative for their own records.
- All modes are offline and read-only. No network access, credential resolution,
  registry/provider writes, workflow dispatch, activation, or mirror propagation
  is implemented.

## Input and output

The module accepts JSON values supplied by the caller. Snapshot source IDs,
source revisions, record IDs, schema versions, evaluation time, and mappings
are explicit inputs. Reports preserve source revisions and deterministic
finding IDs. Payload fields with names suggesting tokens, passwords, secrets,
private keys, authorization headers, or credential values are redacted.

Registry declarations may carry an opaque \`credential_ref\` in the form
\`secret://...\`; the value is never resolved or included in reports. Raw
credential material is rejected. The CLI does not contact the referenced
provider or secret store.

## CLI

Run the offline fixture tests:

\`\`\`sh
python3 -m pytest -q tests/test_registry_governance.py
\`\`\`

ARME inventory audit:

\`\`\`sh
python3 scripts/registry_governance.py audit \\
  --input registry-audit-input.json \\
  --allowed-provider fixture \\
  --output registry-audit-report.json
\`\`\`

ARIE integration audit:

\`\`\`sh
python3 scripts/registry_governance.py integrate \\
  --input registry-integration-input.json \\
  --evaluated-at 2026-12-13T12:30:00Z \\
  --max-age-seconds 3600 \\
  --schema-version 1 \\
  --output registry-integration-report.json
\`\`\`

ARME lifecycle proposal (proposal only; it is not an apply command):

\`\`\`sh
python3 scripts/registry_governance.py plan \\
  --input registry-transition-input.json \\
  --target-state degraded \\
  --expected-revision rev-123 \\
  --policy-version policy-1 \\
  --evidence-ref evidence:review-123 \\
  --output registry-transition-plan.json
\`\`\`

A plan is blocked if its expected revision is stale, the transition is
unsupported, policy version is absent, or evidence references are missing.
Even a \`proposed\` plan has \`execution_enabled=false\` and
\`mutation_enabled=false\`. Any future executor requires separate design,
canonical contract acceptance, delegated #1240 execution, and fresh
operation-specific #1011 authorization at the writer boundary.

## Known limits

This first implementation is deliberately a bounded offline foundation. It
does not fetch live sources, implement provider-specific pagination or health
probes, maintain persistent history, infer authority, resolve conflicts, apply
plans, or prove post-write outcomes. Source completeness and freshness are
only as trustworthy as the supplied snapshot metadata. Reports must retain
those limitations; a clean fixture result is not evidence of live provider
health or end-to-end operational readiness.
