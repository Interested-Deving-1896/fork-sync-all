# Allow & Deny Policy Engine — initial audit and implementation boundary

Issue: [#1254](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1254)  
Related engineering-assurance capabilities: [#1272](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1272)  
Architecture owner: Global Authorization Gate [#1011](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1011)  
Audit baseline: canonical main at fb611ec028ed664a6a572b0b31ade530ad3a22d8 (2026-11-30)

## Ownership and semantic inventory (observed sources)

| Source | Owner / consumer | Actual meaning | Migration rule |
|---|---|---|---|
| scripts/validate-workflows.sh (blob 9c22d13c6bb0dc7f072e172100ba3f2f8c450745) | Template propagation validator | Static allowlist of workflow files eligible for template propagation; not execution permission | Keep validator-owned until parity tests prove equivalent propagation behavior; never reinterpret as dispatch allowlist |
| config/ota-blocklist.yml (blob 21606836b0a46f10b98a53cd458d48b7819987e6) | OTA delivery/discovery | Default exclusions by org/namespace/profile; explicit mirror_chain_opt_in: true is an intentional override | Preserve OTA semantics and opt-in behavior; not a mandatory global security deny |
| config/ota-registry.yml (blob bb6e62f4da7510b82f55db8355c57307b16da2f9) | OTA registration/discovery | Domain-owned registered/opted-in delivery targets; supports disabled entries | OTA remains source of truth; policy consumes typed eligibility facts, does not clone registry |
| config/live-chain-manifest.json (blob 1db1e933f37ad27dfda05f5b4d88269b49a4092a) | Mirror-chain and README policy | Canonical source/mirror namespaces and per-project README managed/exception metadata | Chain/README owners retain authority; no generic allowlist migration |
| FSA API codebase/sync.sh | Codebase sync adapter | Source inspection found a force=true path selecting critical-deploy-gitlab.yml; issue #1011 records a dry-run bypass concern | Treat as a high-priority writer-boundary finding; this PR does not alter the live adapter |
| Workflow Dispatch Engine #1136 | Dispatch catalog/provider adapters | Must distinguish discovery from execution and validate provider/workflow/ref/inputs/policy | Gate dispatch through #1011; do not duplicate its registry or dispatch lifecycle |
| Platform Connector Engine #1149 | Provider adapters and shared transport | Host allowlists belong in shared transport; capability support must be explicit | Consume provider/host trust facts from connector owner; no parallel host registry |

This is a focused, revision-pinned initial inventory, not a claim that every repository consumer or writer has been found. Search coverage and source graph remain incomplete.

## Decision model

The evaluator uses two authorization effects: allow and deny. REQUIRE becomes obligations; CONSTRAIN becomes explicit constraints; OBSERVE becomes an observe_only attribute restricted to an explicit read-only action set.

A policy match is reported as eligible; it is not automatically final authorization. The evaluator sets allowed=false when obligations or constraints remain unverified, or when an observe-only rule matches a non-read action. The Global Authorization Gate must independently verify requirements and remains the sole authority.

Mandatory global deferrals are passed as a separate trusted control-plane input. They are not accepted from the user-editable policy bundle; a bundle containing that field is rejected.

## Implemented offline contract (this PR)

- Versioned policy-bundle JSON Schema with exact scalar selectors only.
- Pure Python evaluator with stable policy digest, exact-match selectors, deny-overrides-allow, default deny, expiry, immutable request binding, and explainable reason codes.
- Trusted mandatory deferrals are separate evaluator input and cannot be overridden by policy rules.
- eligible is distinct from allowed; unmet obligations/constraints and observe-only writes cannot produce final authorization.
- Defensive checks for malformed rules, duplicate IDs, invalid effects, timestamps, and metadata.
- Adversarial unit tests for positive and negative behavior.

Selectors are deliberately exact-match only. Exceptions, provider capability inference, registry migration, and production integration are not implemented.

## Deliberate non-goals

No production activation, #1011 integration, dispatch, repository writes, mirror propagation, OTA delivery, credential or settings changes, publication, signing, deployment, installation, cancellation, or cleanup. The evaluator is an offline policy primitive pending schema-validation CI, broader adversarial review, and integration at every dispatch and writer boundary.
