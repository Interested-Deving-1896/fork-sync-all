# Allow & Deny Policy Engine — initial audit and implementation boundary

Issue: [#1254](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1254)  
Architecture owner: Global Authorization Gate [#1011](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011)  
Audit baseline: canonical `main` at `fb611ec028ed664a6a572b0b31ade530ad3a22d8` (2026-11-30)

## Ownership and semantic inventory (observed sources)

| Source | Owner / consumer | Actual meaning | Migration rule |
|---|---|---|---|
| `scripts/validate-workflows.sh` (blob `9c22d13c6bb0dc7f072e172100ba3f2f8c450745`) | Template propagation validator | Static allowlist of workflow files eligible for template propagation; not execution permission | Keep validator-owned until parity tests prove equivalent propagation behavior; never reinterpret as dispatch allowlist |
| `config/ota-blocklist.yml` (blob `21606836b0a46f10b98a53cd458d48b7819987e6`) | OTA delivery/discovery | Default exclusions by org/namespace/profile; explicit `mirror_chain_opt_in: true` is an intentional override | Preserve OTA semantics and opt-in behavior; not a mandatory global security deny |
| `config/ota-registry.yml` (blob `bb6e62f4da7510b82f55db8355c57307b16da2f9`) | OTA registration/discovery | Domain-owned registered/opted-in delivery targets; supports disabled entries | OTA remains source of truth; policy consumes typed eligibility facts, does not clone registry |
| `config/live-chain-manifest.json` (blob `1db1e933f37ad27dfda05f5b4d88269b49a4092a`) | Mirror-chain and README policy | Canonical source/mirror namespaces and per-project README managed/exception metadata | Chain/README owners retain authority; no generic allowlist migration |
| FSA API `codebase/sync.sh` | Codebase sync adapter | Source inspection found a `force=true` path selecting `critical-deploy-gitlab.yml`; issue #1011 records a dry-run bypass concern | Treat as a high-priority writer-boundary finding; this PR does not alter the live adapter |
| Workflow Dispatch Engine [#1136](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1136) | Dispatch catalog/provider adapters | Must distinguish discovery from execution and validate provider/workflow/ref/inputs/policy | Gate dispatch through #1011; do not duplicate its registry or dispatch lifecycle |
| Platform Connector Engine [#1149](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1149) | Provider adapters and shared transport | Host allowlists belong to shared transport; capability support must be explicit | Consume provider/host trust facts from connector owner; no parallel host registry |

This is a focused, revision-pinned initial inventory, not a claim that every repository consumer or writer has been found. Search coverage and source graph remain incomplete.

## Decision model

The evaluator uses two authorization effects: `allow` and `deny`. Additional concepts are represented as decision metadata rather than competing effects:

- **REQUIRE** → obligations (for example, a human approval or verified provenance).
- **CONSTRAIN** → explicit constraints returned with the decision.
- **OBSERVE** → an `observe_only` decision attribute; it does not grant write authority.

This keeps one unambiguous authorization effect while allowing callers to enforce additional requirements. Callers must treat unmet obligations/constraints as not authorized.

## Implemented offline contract (this PR)

- Versioned JSON Schema for policy bundles.
- Pure Python evaluator with stable policy digest, exact-match selectors, explicit deny-overrides-allow, default deny, expiry, mandatory non-overridable deferrals, request binding to action/plan digest/operation ID, and explainable reason codes.
- REQUIRE/CONSTRAIN/OBSERVE metadata support.
- Unit tests for allow, default deny, deny precedence, mandatory deferral, expiry, incomplete binding, wildcard non-expansion, metadata and digest stability.

Selectors are deliberately exact-match only. Wildcards, inheritance, exceptions, provider capability inference, and registry migration are not implemented. A malformed or unknown effect cannot grant access.

## Deliberate non-goals

No production activation, #1011 integration, dispatch, repository writes, mirror propagation, OTA delivery, credential or settings changes, publication, signing, deployment, installation, cancellation, or cleanup. The evaluator is not yet a complete authorization gate; it is an offline primitive pending schema validation, adversarial review, and integration at every dispatch and writer boundary.
