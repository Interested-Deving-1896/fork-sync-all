# Agnostic Git Repository Settings Engine

- Stable proposal ID: `agnostic-git-repository-settings`
- Contract version: `1.0.0`
- Initial mode: offline evaluation and non-executable remediation planning.
- Registry and workflow status: pending #1168 and #1175; no registration or binding is made here.

## Responsibilities and ownership

The engine validates exact provider/host/namespace/immutable-ID/canonical-path identity, provider capability evidence, observations, explicit desired-state profiles, drift findings, remediation proposals, and read-back verification results.

It is not an authorization authority, policy engine, repository inventory, provider registry, mutation executor, scheduler, dispatcher, evidence journal, or dashboard. #1011 remains the sole authorization authority; #1168 the registry; #1175 workflow binding; #1240 mutation planning/execution; #1548 applicable policy evidence. Provider identity and read-only collection remain with #1149 and existing adapters; #1410 owns repository/platform identity contracts; #1237/#1248 own operation/evidence provenance.

## Contract documents

The v1 JSON Schema pack includes a typed repository-setting catalog (value type, scope, mutability, provider-native key, constraints and extensions) as well as provider capabilities, observations, desired state, findings, plans and verification. It is `schemas/agnostic-git-repository-settings/v1/contracts.schema.json`. The dependency-free reference evaluator is `fsa_engines/agnostic_git_repository_settings.py`. The pack defines provider capabilities, observations, desired state, drift findings, remediation plans, and verification results. Every document has `contract_version: 1.0.0`.

Desired entries explicitly distinguish a value from unset; omission is not unset. Provider-native semantics are preserved and no GitHub/GitLab equivalence is inferred. Observations carry API and collector versions, timestamps, coverage and pagination completeness. Secret/write-only values are not disclosed.

## Drift and plans

Classifications are compliant, drifted, unknown, inaccessible, unsupported, inherited, conflicting, stale, and not applicable. Missing, partial, stale, inaccessible, inherited, conflicting, unsupported, and write-only evidence cannot be treated as compliant.

Plans are deterministic SHA-256-addressed proposals with exact target identity, expected prior value, proposed state, operation identifier, preconditions, postconditions, risk class, and evidence digests. Every plan has `mode: plan_only` and `execution_authorized: false`. The implementation contains no provider transport, credential reader, workflow dispatch, or writer. Future execution requires fresh operation-bound #1011 authorization at the writer boundary and #1240 delegation.

`verify` is a pure comparison against an already supplied observation; it does not fetch provider state. A verified result is only as authoritative as the supplied read-back evidence.

## Tests

Run `python3 -m pytest tests/test_agnostic_git_repository_settings.py -q`. Synthetic GitHub and GitLab fixtures cover supported and divergent semantics, stale/partial/missing evidence, inaccessible, inherited, unsupported, conflicting and write-only states, malformed input, target mismatch, deterministic planning and read-back comparison.
