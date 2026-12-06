# Git Platform Audit & Resolve Engine

## Initial implementation slice

`scripts/git-platform-audit-resolve.py` evaluates a normalized, revision-pinned
provider snapshot against the existing `config/live-chain-manifest.json`
admission manifest. It is deliberately offline: provider collection remains
owned by the #1149 adapters, chain membership by #985, credential health
references by #1234, mutation authorization by #1011, and engine registration
by #1168.

The input contract is `schema/git-platform-audit-snapshot.schema.json`.
A collector must record the exact source Git revision, observation time, and
pagination totals. A snapshot with incomplete pagination is inconclusive for
absence/admission conclusions. The current v1 chain manifest is interpreted
as an expected set of provider-qualified source and mirror repository
identities; no equality of refs or metadata is inferred from that manifest.

Credential evidence contains only a non-secret `credential_ref`, health
status, and check timestamp. References must match the strict `ref:<opaque-id>`
or `secret://<path>` grammar; userinfo, query strings, fragments, bearer/JWT/PAT
material, and private-key text are rejected before they can enter a report. The
JSON Schema and evaluator enforce the same grammar. The evaluator does not
accept or need credential values and never rotates credentials.

## Run

```bash
python3 scripts/git-platform-audit-resolve.py --snapshot /path/to/snapshot.json
pytest -q tests/test_git_platform_audit_resolve.py
```

The report includes deterministic findings and exact-target remediation
proposals. Every proposal is marked `authorization_required: true` and
`execution_enabled: false`. The tool has no provider network client and no
writer. It cannot authorize itself or perform repairs.

## Current limitations

- The canonical engine manifest schema/path remains unresolved by #1168; this
  implementation does not invent or modify a registry entry.
- The v1 live-chain manifest models source/mirror namespaces and project names,
  not per-edge ref policy. The evaluator therefore does not claim ref equality.
- Provider adapters must independently establish host identity, trusted origin,
  pagination completeness, and evidence provenance before producing a snapshot.
- This is an offline evaluator, not yet a live collector or end-to-end provider
  conformance implementation.
