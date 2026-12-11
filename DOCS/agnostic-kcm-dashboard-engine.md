# Agnostic KCM Dashboard Engine

**Status:** staged contract, version 0.1.0  
**Canonical owner:** `Interested-Deving-1896/fork-sync-all`  
**Manifest:** [`config/kcm-dashboard-engine.json`](../config/kcm-dashboard-engine.json)  
**Schema:** [`schema/kcm-dashboard-engine.schema.json`](../schema/kcm-dashboard-engine.schema.json)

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

The engine must preserve the existing separation of concerns:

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

The existing `vendor/infra-dashboard` remains the current web dashboard component. `setup-dashboard-vars.yml` only configures its Vite repository variables; it is not itself a dashboard engine. These distinctions are intentionally preserved.

## KDE Union integration

The KDE Union Engine is named as a target surface, not assumed to be implemented. A repository-wide search of the FSA, KDE Neon Editions and System Settings repositories did not reveal a discoverable, versioned KDE Union Engine API or adapter contract.

The binding therefore remains **contract-only** until its canonical repository and interface are registered. The adapter contract must provide:

1. Capability discovery and version negotiation.
2. A sanitized read-only state snapshot with source, observation time, freshness, and evidence identifiers.
3. A consistent action descriptor (label, risk, required permission, confirmation text, and availability).
4. Explicit consent and a handoff to the FSA authorization gate for every write.
5. Progress, completion, cancellation, and error reporting without bypassing the originating workflow.
6. Accessibility, localization, and keyboard-navigation requirements for KCM presentation.

The KDE adapter must not directly call GitHub APIs with embedded credentials, invoke shell commands with privileged tokens, or reimplement FSA authorization.

## State and evidence contract

Every displayed status must be one of `healthy`, `degraded`, `failed`, `running`, `queued`, or `unknown`. A missing, stale, partial, or contradictory observation is `unknown` or `degraded`, never green by default.

Every observation should carry:

- source provider and source workflow/component;
- observed-at timestamp and freshness/expiry;
- workflow run ID and URL when applicable;
- head commit SHA and target repository/ref when applicable;
- normalized state plus the original provider conclusion;
- evidence and limitations.

A green workflow alone is not proof that the entire mirror chain, dashboard, KDE surface, or downstream platform is healthy.

## Action and authorization model

The initial engine is read-only:

- `observe` is enabled.
- `configure` is disabled.
- `dispatch` is disabled.

The manifest deliberately records the current workflow actions without enabling dispatch from the dashboard. A future action broker must:

1. Reuse FSA Global Authorization Gate #1011 and its current allowlist.
2. Default-deny unknown, stale, unregistered, or unauthorized requests.
3. Run quota preflight and existing workflow-specific input validation.
4. Require explicit user confirmation for every write or dispatch.
5. Record actor, target, inputs (redacted), authorization decision, run ID and resulting evidence.
6. Never expose tokens/secrets to KCM or web presentation code.
7. Never merge pull requests, change credentials, alter branch protection, mirror repositories, deploy, or perform other high-impact operations from the dashboard.

No new provider mutation or live workflow dispatch is enabled by this PR.

## Rollout gates

| Stage | Scope | Exit criteria |
|---|---|---|
| 0 — contract | Manifest, schema, source inventory, authorization boundaries | Schema and workflow-reference tests pass |
| 1 — read-only aggregator | Normalize workflow, telemetry, runner, quota and README health | Fixture tests, freshness tests, no-secret tests |
| 2 — KDE Union adapter | Bind KDE Union to the versioned read-only contract | Owning repo/API registered; KCM build and desktop tests pass |
| 3 — guarded actions | Offer allowlisted workflow actions | #1011 authorization, explicit consent, quota and audit tests |
| 4 — production | Enable stable KDE/web/CLI surfaces | Cross-surface conformance, accessibility, security and end-to-end tests |

The engine remains staged until these gates are satisfied. The manifest is a contract and registry entry; it is not a claim that the aggregator or KDE plugin is already running.

## Validation

Run:

```bash
python3 scripts/validate-kcm-dashboard-engine.py
```

The validator checks manifest structure, fail-closed authorization defaults, and that every registered workflow file exists.
