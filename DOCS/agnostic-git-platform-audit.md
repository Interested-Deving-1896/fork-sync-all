# Agnostic Git Platform Audit & Resolve Engine (foundation)

This is an offline, read-only evidence evaluator and remediation planner. It is
not a provider adapter, mirror writer, workflow dispatcher, credential broker,
scheduler, registry, or authorization authority.

## Input

Run:

```sh
python3 scripts/agnostic-git-audit.py evidence.json --pretty
python3 scripts/agnostic-git-audit.py - < evidence.json
```

The version 1.0 evidence envelope contains:

- `source_revision`: full commit SHA identifying the collector/source revision.
- `providers[]`: stable provider identity, HTTPS host, and explicit inventory
  coverage (`pages_fetched`, `pages_expected`, `complete`, `errors`).
- `repositories[]`: provider-qualified stable ID, role, accessibility, exact
  observed head SHA, and snapshot revision. Mirrors reference their canonical
  repository ID.
- `edges[]`: explicit source/target relationship and policy ID. Direction is
  data, not inferred by the engine.

Secret-bearing input fields are rejected. A `credential_ref` may identify an
external credential reference but no credential value is accepted or emitted.
Provider hosts must be HTTPS and cannot contain userinfo, query, or fragment.

## Interpretation

- Different head SHAs are reported as `revision_divergence`; the engine does
  not infer ahead/behind or ancestry from hashes.
- Incomplete pagination, collection errors, or inaccessible repositories
  prevent a parity conclusion.
- Equal heads are reported as `same_revision`.
- Each actionable finding yields only a non-executable, blocked human-review
  plan bound to exact source/target repository IDs and observed SHAs.
- Authorization remains `not_requested`, default-deny, and owned by #1011.
- The output records an empty `side_effects` list. No provider API, Git command,
  workflow, or writer is called.

## Ownership and integration

This foundation consumes evidence contracts rather than duplicating provider
operations (#1149), mirror topology/admission (#985), credential health
references (#1234), global authorization (#1011), or engine registration
(#1168). It deliberately does not register itself: #1168 remains the sole
registration authority, and its current authoritative manifest path/contract
must be established before any registration change.

The current Git platform adapter exposes authenticated clone/push URL helpers
and repository creation in the same shell abstraction. This evaluator does not
call or modify those paths. Migration to live read-only collection requires a
separate contract-conformance step, host/redirect controls, bounded pagination,
and provider-specific tests. No live workflows, credentials, mirrors, or
repository settings are changed by this implementation.

## Tests

```sh
python3 -m unittest tests/test_agnostic_git_audit.py
```

The fixtures cover divergence without ancestry assumptions, exact head parity,
incomplete pagination, inaccessible repositories, secret-field rejection,
host validation, duplicate identities, determinism, and blocked remediation.
