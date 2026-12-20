# Agnostic Engine Repository Generation Engine

## Purpose

Produce one deterministic standalone-repository export plan per eligible engine while keeping the FSA engine directory and canonical registry authoritative.

## Registry integration

The engine accepts an explicit registry snapshot. The canonical registry is being established by #1168; this implementation intentionally does not guess its file path, schema, or discover engines from arbitrary directories. A future registry adapter must map the authoritative manifest into the typed records consumed by `build_export_plan`.

## Lifecycle

1. Read a pinned registry/source snapshot.
2. Validate engine identity, lifecycle state, repository naming, license, source path, and explicit export allowlist.
3. Exclude pending, blocked, deprecated, private, and non-exportable records.
4. Produce deterministic per-engine export manifests and a canonical plan digest.
5. Report projection drift without overwriting either side.

## Authority and safety

- FSA canonical source remains authoritative; standalone repositories are projections.
- The current module is offline and plan-only. It does not create repositories, push commits, publish releases, or synchronize mirrors.
- No authorization is evaluated here. #1011 remains the sole authorization authority.
- Future provider writes must use the existing repository-creation/mutation owners and #1240, with fresh #1011 authorization at each writer boundary.
- Reuse #962 lifecycle, #1168 registry, #1175 workflow bindings, #1237/#1248 evidence, and #1059 pre/postflight.
- Missing or incomplete registry metadata fails closed. A planned export is not proof that a repository exists or is synchronized.
