# FSA Operating-Mode Contract v1 and Offline Route Selection

## Status

This is an offline-first implementation foundation. It is not registered as a production engine, is not bound to workflows, and does not change runtime behavior. The route selector is advisory only. The global authorization gate remains the sole authority for protected operations.

## Shared contract

`schemas/fsa-operating-mode.v1.schema.json` defines a provider-neutral envelope for:
- operation identity and requested capability;
- canonical repository identity and provider;
- execution mode and node role as separate dimensions;
- classification state and provenance-bearing evidence, including source, observation time, trust and optional expiry;
- policy outcome (`allow`, `deny`, or `hold`) and stable reason codes;
- optional route recommendation explicitly marked `recommendation_only`.

The contract deliberately does not carry credentials, tokens, authorization payloads, or provider-specific mutable state. `authorization_reference` is an opaque reference only; it is not a grant. Version changes must be additive within v1; incompatible semantics require a new major contract version and explicit migration.

## Mode-detection evaluator

`scripts/fsa_mode_detect.py` classifies only from caller-supplied, verified, time-bounded evidence. Missing evidence stays unknown; contradictory evidence remains conflicting; absent credentials and failed lookups are never treated as proof of autonomy. Evidence must have an observation time and expiry and must be valid at the caller-supplied evaluation time. The evaluator makes no provider calls and does not modify the existing shell detector or its consumers.

## Safest-route selector

`scripts/fsa_safest_route.py` accepts caller-supplied candidate routes and deterministically ranks only candidates with positive evidence for trust, freshness, scope, minimal credentials, reversibility and policy compatibility. It then prefers lower blast radius, fewer external dependencies, and stronger locality, with route ID as a deterministic tie-breaker.

Missing, false, malformed or out-of-range safety facts exclude a candidate. If no candidate is demonstrably safe, the result is `hold`. The selector performs no provider access, dispatch, mutation, or authorization. A route recommendation never bypasses the global authorization gate.

## Consumer inventory

`scripts/fsa_mode_consumer_inventory.py` provides a reproducible source scan for mode and role signals across workflow, script, adapter, configuration, test, documentation, GitLab CI and agent-instruction paths. It records matching file paths, line numbers and signal categories. Its output intentionally states `scoped_scan_not_proof_of_completeness`: generated files, dynamic references, external reusable workflows, expression indirection and unscanned locations may still require manual review.

Initial code-search findings include:

| Consumer group | Confirmed paths |
|---|---|
| Managed-mode workflow consumers | `.github/workflows/create-readmes.yml`, `cleanup-branches.yml`, `lts-readmes.yml`, `update-infra-deps.yml`, `rebase-prs.yml`, `verify-fork-integrity.yml`, `resolve-failures.yml`, `update-readmes.yml`, `check-accessibility.yml`, `sync-registry-sources.yml`, `translate-readmes.yml`, `validate-config.yml`, `sync-forks.yml`, `queue-manager.yml`, `quota-reserve.yml`, `quota-monitor.yml`, `rate-limit-rerun.yml`, `runner-status.yml`, `notify-poller.yml` |
| Node-role / mirror workflow consumers | `.github/workflows/mirror-to-osp.yml`, `mirror-osp-to-gitlab.yml`, `mirror-chain-dispatch.yml`, `notify-poller.yml` |
| Direct shell / adapter consumers | `scripts/includes/fsa-mode.sh`, `scripts/includes/fsa-node-identity.sh`, `fsa-api/core/adapters/codebase/sync.sh`, `scripts/reconcile-identity-assets.sh` |
| Configuration, tests and docs | `config/template-manifest.yml`, `config/bootstrap-profile.yml`, `config/support-bundle.yml`, `tests/test_sync_forks_managed_mode.py`, `tests/test_flush_lifecycle.py`, `tests/test_sync_template_runtime_controls.py`, `tests/test_notifications.py`, `.gitlab-ci.yml`, `AGENTS.md`, `DOCS/generated/glossary.md`, `scripts/generate-book-pages.py` |

This list is an initial confirmed inventory, not a claim that all consumers have been found. The generated scanner output should be reviewed and reconciled against this hand-identified list before any migration.

## Compatibility and migration rules

1. Unknown, conflicting, stale or unavailable evidence remains explicit; it must never be coerced into autonomous mode.
2. Node role and execution mode are independent; neither implies the other.
3. Detection classifies context; policy evaluates capability; route selection recommends a path; authorization remains separate.
4. No workflow consumer should migrate until its current action, fallback behavior, exact operation scope and authorization boundary are documented.
5. GitHub Actions, GitLab CI, Bash and Python adapters must consume the same contract semantics and fixtures. Provider-specific adapters may collect evidence but must not redefine policy.
6. The existing canonical engine registry, workflow-binding registry, dispatch authority, operation-identity/proof boundary and global authorization gate retain their existing ownership. This work creates none of those authorities.

## Offline checks

Run:

```sh
python3 -m unittest discover -s tests -p 'test_fsa_operating_mode_offline.py' -v
python3 -m json.tool schemas/fsa-operating-mode.v1.schema.json >/dev/null
python3 -m json.tool tests/fixtures/fsa-operating-mode.v1.json >/dev/null
python3 scripts/fsa_mode_consumer_inventory.py --root .
printf '%s\n' '{"routes":[]}' | python3 scripts/fsa_safest_route.py
```

The final command should return a HOLD recommendation. No live provider access is needed.
