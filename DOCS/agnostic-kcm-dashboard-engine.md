# Agnostic KCM Dashboard Engine

**Status:** staged contract, version 0.1.0  
**Canonical owner:** `Interested-Deving-1896/fork-sync-all`  
**Manifest:** [`config/kcm-dashboard-engine.json`](../config/kcm-dashboard-engine.json)  
**Schema:** [`schema/kcm-dashboard-engine.schema.json`](../schema/kcm-dashboard-engine.schema.json)  
**Snapshot adapter:** [`scripts/kcm-dashboard-snapshot.py`](../scripts/kcm-dashboard-snapshot.py)  
**Web consumer:** [`vendor/infra-dashboard/public-dashboard/src/routes/fsa.tsx`](../vendor/infra-dashboard/public-dashboard/src/routes/fsa.tsx)

## Purpose

The Agnostic KCM Dashboard Engine (AKDE) is a provider-neutral orchestration and presentation contract for exposing FSA dashboard information and approved operations through a consistent interface. It composes existing FSA dashboard-related workflows and actions with presentation adapters, including a future KDE Union surface.

It is not a replacement for the existing dashboard, workflow engines, FSA authorization gate, or provider APIs. It is the integration layer that discovers capabilities, normalizes state, attaches evidence and freshness, and exposes safe actions to a presentation surface.

## Architecture

```text
                   Agnostic KCM Dashboard Engine
             (capability registry, state, policy, evidence)
                                |
             +------------------+------------------+
             |                  |                  |
       FSA Web Dashboard    KDE Union KCM       CLI / TUI
       infra-dashboard      presentation        presentation
             |                  |                  |
             +------------------+------------------+
                                |
                    FSA dashboard adapters
                                |
        +-----------------------+-----------------------+
        |                       |                       |
  Workflow telemetry     Runner / quota state     README / mirror health
        |                       |                       |
        +-----------------------+-----------------------+
                                |
                Existing FSA workflows and actions
                                |
         GitHub Actions API / provider-neutral adapters
                                |
             FSA Global Authorization Gate (#1011)
```

## Ownership and boundaries

- **FSA control plane:** owns policy, authorization, provider credentials, quota admission, workflow dispatch and audit evidence.
- **Dashboard engines/workflows:** remain the source of their own domain data and operations.
- **AKDE:** discovers and composes their declared capabilities; it does not duplicate their implementation.
- **KDE Union:** is a presentation adapter. It consumes a versioned, sanitized capability/state contract and never receives provider tokens or secrets.
- **Other surfaces:** web, CLI and TUI consume the same normalized model; KDE-specific UI is not required for core functionality.

## Initial FSA capability inventory

The staged manifest registers these existing workflows as dashboard sources:

| Workflow | Dashboard role | Initial exposure |
|---|---|---|
| `readme-subsystem-status.yml` | README/profile chain health | View current status and evidence |
| `pipeline-telemetry.yml` | Workflow/job/step telemetry | View run traces, metrics and report |
| `runner-status.yml` | Runner and queue capacity | View capacity and queue state |
| `workflow-completion-router.yml` | Completion routing | View routing health; dispatch remains disabled |
| `quota-monitor.yml` | Quota/run monitoring | View quota state; dispatch remains disabled |
| `setup-dashboard-vars.yml` | Dashboard configuration | View configuration state; writes remain disabled |

The existing `vendor/infra-dashboard` remains the current web dashboard component. Its public-dashboard application now has an FSA Operations route at `/fsa`, with workflow health, run links, freshness, summary counts and core API quota. The FSA navigation link is available from the existing package/mirror dashboard header. The UI refreshes the read-only snapshot periodically and offers a manual refresh; it has no configure or dispatch controls.

## Read-only snapshot adapters

There are two consumers of the same six-workflow source inventory:

1. `scripts/kcm-dashboard-snapshot.py` is the standard-library CLI/CI adapter. It calls the GitHub Actions workflow-runs read API and GitHub core rate-limit read endpoint. It emits a sanitized JSON snapshot with source workflow, latest run ID/URL, branch and head SHA; normalized state, provider conclusion, observation timestamp and stale flag; remaining core quota and reset time; and explicit capability flags showing configure and dispatch disabled.
2. The self-hosted Bun dashboard server exposes `GET /api/fsa/snapshot`. It performs the same read-only provider calls server-side, caches the sanitized response for 60 seconds, and supplies it to the `/fsa` UI. The GitHub token is never compiled into Vite assets or returned to the browser.

The CLI adapter requires `GH_TOKEN` or `GITHUB_TOKEN` with read access. The self-hosted web adapter requires runtime-only `FSA_DASHBOARD_GITHUB_TOKEN` (or a supported server-side token alias) and an explicit `FSA_DASHBOARD_REPOSITORY=owner/repo`. These must be read-only credentials with Actions read access. Never use a `VITE_*` variable for a token. No repository identity is hardcoded as a deployment fallback.

Both adapters are GET-only. They never write to GitHub, dispatch workflows, return credentials, or pass tokens to the presentation layer. API failures and stale observations are represented as `unknown`, not healthy.

The focused `KCM Dashboard Contract` workflow grants only `actions: read` and `contents: read`. It runs manifest/schema and Python fixture tests, builds the integrated public-dashboard Docker image, scans browser assets for server-only token/Redis configuration, starts the image without a GitHub token to verify the `/fsa` route and fail-closed `503` response from the snapshot endpoint, and performs a separate live read-only snapshot smoke test with the ephemeral `GITHUB_TOKEN`. The generated JSON is validated in the runner's temporary directory and is not published as an artifact. The workflow is registered in `scripts/validate-workflows.sh` so FSA's strict workflow allowlist remains satisfied.

```bash
GH_TOKEN="$GH_TOKEN" python3 scripts/kcm-dashboard-snapshot.py --repository "$GITHUB_REPOSITORY"
```

### Web deployment boundary

The `/fsa` data endpoint requires the self-hosted Bun server. Static GitHub Pages/GitLab Pages builds remain available for the existing package and mirror features, but cannot safely host a private GitHub token or the protected snapshot endpoint. On a static deployment, the FSA page displays an unavailable state rather than falling back to browser-side credentials.

## KDE Union integration

The KDE Union Engine is named as a target surface, not assumed to be implemented. A repository-wide search of the FSA, KDE Neon Editions and System Settings repositories did not reveal a discoverable, versioned KDE Union Engine API or adapter contract.

The binding therefore remains **contract-only** until its canonical repository and interface are registered. The adapter contract must provide capability discovery/version negotiation, sanitized state snapshots, action descriptors, explicit consent and FSA authorization handoff, progress/error reporting, accessibility, localization and keyboard navigation.

The KDE adapter must not directly call GitHub APIs with embedded credentials, invoke shell commands with privileged tokens, or reimplement FSA authorization.

## Action and authorization model

The initial engine is read-only:

- `observe` is enabled.
- `configure` is disabled.
- `dispatch` is disabled.

A future action broker must reuse FSA Global Authorization Gate #1011 and its current allowlist, default-deny unknown/stale/unauthorized requests, run quota preflight and workflow-specific input validation, require explicit confirmation for every write, and record actor/target/redacted inputs/authorization/run evidence. It must never expose tokens to KCM/web code or merge, deploy, rotate credentials, alter branch protection, or mirror repositories.

No provider mutation or live workflow dispatch is enabled by this PR.

## Rollout gates

| Stage | Scope | Exit criteria |
|---|---|---|
| 0 — contract | Manifest, schema, source inventory, authorization boundaries | Schema and workflow-reference tests pass |
| 1 — read-only aggregator | Workflow, telemetry, runner, quota and README health snapshots | Fixture, freshness, no-secret and failure tests pass |
| 2 — KDE Union adapter | Bind KDE Union to the versioned read-only contract | Owning repo/API registered; KCM build and desktop tests pass |
| 3 — guarded actions | Offer allowlisted workflow actions | #1011 authorization, explicit consent, quota and audit tests |
| 4 — production | Enable stable KDE/web/CLI surfaces | Cross-surface conformance, accessibility, security and end-to-end tests |

The web route is now a real, build-checked read-only consumer, but the engine remains staged until KDE Union's canonical API, a native KCM adapter/build, cross-surface conformance and the remaining security/production gates are satisfied. The web consumer is not a production KDE plugin or an enabled action broker.
