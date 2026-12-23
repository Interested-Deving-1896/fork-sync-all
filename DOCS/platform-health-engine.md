# GitHub Service Health and AI-Agent Load Resilience

## Status

Proposal for FSA architecture. This document does not enable polling, webhooks, workflow dispatch, automatic retries, or provider writes. Implementation should proceed through the repository's authorization and validation gates.

## Purpose

FSA should understand when GitHub or a relevant GitHub component is degraded, distinguish confirmed provider incidents from independent observations, and adapt its own workload so that FSA does not amplify an upstream incident.

The capability should combine three kinds of input:

1. **Official provider status:** [GitHub Status](https://www.githubstatus.com/) is the authoritative public source for GitHub incident announcements, component state, maintenance, and historical incident updates. Prefer its published Atom/RSS feeds and supported notification mechanisms over HTML scraping.
2. **Independent status aggregation:** [StatusGator — GitHub](https://statusgator.com/services/github) is a secondary signal. It can add outage reports and an independent view, but its observations may be delayed, incomplete, or based on user reports. It must never silently override GitHub's official status.
3. **Operational lessons about AI-agent load:** [GitHub Infrastructure Buckles Under AI Agent Commits](https://zenvanriel.com/ai-engineer-blog/github-ai-agent-commits-infrastructure-crisis/) is a third-party analysis, not a provider status feed or independently verified incident dataset. Treat its numerical claims and causal explanations as hypotheses until corroborated by primary sources. Its useful design themes are commit/PR volume, CI fan-out, rate limits, agent concurrency, local validation, batching, and graceful degradation.

## Proposed FSA capability

Establish a **Git Platform Availability and Agent-Load Resilience Engine** (working name: `platform-health-engine`) as a shared platform capability, not a GitHub-only workflow. It should eventually support GitHub and GitLab through provider adapters while retaining provider-specific status semantics.

### 1. Provider status adapters

- GitHub adapter: consume official status feed/API or supported webhook notifications; preserve source timestamps, incident identifiers, affected components, lifecycle state, and source URL.
- StatusGator adapter: use a documented and authorized integration/API if available. Do not build brittle HTML scraping or treat crowd reports as confirmed provider incidents.
- Future GitLab adapter: use GitLab's official status source with the same normalized internal event model.
- Every observation records provider, source, observed-at time, source-updated time (when available), freshness, and raw-source reference.

### 2. Normalized incident and component model

Represent at least:

- provider and service/component;
- incident identifier and source;
- state: operational, maintenance, degraded, partial outage, major outage, investigating, monitoring, resolved, or unknown;
- severity and affected capabilities;
- first observed, provider-reported, updated, and resolved timestamps;
- confidence/provenance and freshness;
- related FSA workflows or operations.

Keep **provider-reported state**, **independent observations**, and **FSA's own synthetic checks** separate. Do not collapse them into one unqualified green/red value.

### 3. FSA dependency map

Map provider components to the FSA operations that depend on them. Initial GitHub mapping should include:

| GitHub component/capability | FSA impact to evaluate |
|---|---|
| Git operations | fetch, clone, push, branch synchronization |
| API requests | repository discovery, metadata, issue/PR operations |
| Actions | workflow dispatch, queueing, execution, artifacts |
| Pull Requests / Issues | PR/MR coordination and issue tracking |
| Webhooks | event-driven synchronization and PR-event handling |
| Packages / Releases | package and release publication workflows |
| Copilot / agent services | optional AI-assisted development dependencies |
| Codespaces | optional development-environment dependency |

The mapping must be configurable: not every FSA workflow depends on every component.

### 4. Health-aware scheduling and graceful degradation

The engine should publish a health snapshot for the scheduler and workflow entry points. Policies should be conservative and operation-specific:

- Continue local, offline, read-only planning and validation when possible.
- Defer non-urgent provider writes and bulk fan-out during a confirmed relevant degradation.
- Avoid starting large batches of repository operations while Git operations, API, Actions, or webhooks are impaired.
- Use bounded retries with exponential backoff, jitter, retry budgets, and idempotency checks.
- Coalesce duplicate queued work; do not turn a transient provider failure into a retry storm.
- Distinguish provider outages from GitHub API quota exhaustion, authentication/permission failures, repository-specific failures, and FSA's own CI failures.
- Resume gradually after recovery, with queue draining and concurrency ramps rather than releasing the entire backlog at once.
- Treat stale or unavailable status data as **unknown**, not operational. Apply a conservative policy to high-volume work while preserving safe local work.

No status signal should automatically authorize a merge, release, deployment, token change, protected workflow dispatch, mirror propagation, or other high-impact action.

### 5. AI-agent change-volume governance

Introduce configurable controls for agent-generated work:

- one task/branch per bounded unit of work;
- local formatting, linting, schema checks, and tests before remote pushes where practical;
- meaningful commit batching rather than one remote commit per tiny edit;
- configurable per-repository and global limits for concurrent agents, open agent PRs, dispatches, and write operations;
- deduplication of repeated agent requests and prevention of duplicate PR creation;
- queueing and back-pressure when CI or provider capacity is constrained;
- explicit attribution of agent-generated commits and PRs;
- bounded task duration and retry counts, with human escalation when a task repeatedly fails.

Limits should be measured and tuned from FSA telemetry, not copied from unverified figures in a blog post. Do not suppress legitimate human work based solely on an AI attribution label.

### 6. Observability and reporting

Provide a compact health summary for each run:

- provider/component state and source;
- status freshness and confidence;
- operations allowed, deferred, or skipped and the policy reason;
- queue depth, concurrency, retry count, and retry-budget use;
- GitHub API quota snapshot as a separate dimension;
- time to recovery and backlog-drain progress.

Never log credentials, tokens, authorization headers, or sensitive payloads.

## Proposed architecture placement

Keep the capability reusable across FSA's GitHub and GitLab platform adapters:

- `platform-health-engine/`: normalized status model, source adapters, policy evaluation, and health snapshots;
- scheduler/workflow integration: consume policy decisions at workflow entry points;
- `config/platform-health.yml`: provider components, workflow dependencies, freshness windows, thresholds, and conservative operating modes;
- `schemas/platform-health/`: versioned schemas for observations, incidents, component states, and policy decisions;
- `tests/platform-health/`: deterministic fixtures for incident transitions, stale feeds, conflicting sources, recovery, rate limits, retry storms, and queue draining;
- `DOCS/platform-health-engine.md`: operator guide, source limitations, policy semantics, and recovery procedures.

These are proposed paths, not claims that the directories or implementation already exist. Align final placement with existing FSA engine, schema, and test conventions before adding runtime code.

## Rollout sequence

1. **Inventory and design:** map current FSA workflows to GitHub/GitLab dependencies and identify existing quota, retry, queue, and concurrency controls.
2. **Documentation and schemas:** define the normalized model, policy contract, provenance rules, and fixtures.
3. **Offline evaluator:** replay saved status fixtures and verify policy decisions without network access or provider writes.
4. **Read-only observation:** opt-in collection of status observations and health summaries; no workflow blocking or dispatch.
5. **Dry-run policy:** report which work would be deferred, with no change to existing execution.
6. **Narrow enforcement:** enable conservative gating for selected non-urgent, high-volume workflows after tests and explicit authorization.
7. **Provider parity:** add GitLab and other platform adapters using the same normalized contract.
8. **Operational review:** measure false positives, missed incidents, recovery behavior, queue-drain time, API quota impact, and agent throughput before widening rollout.

## Acceptance criteria

- Official and secondary sources remain distinguishable and traceable.
- Stale, missing, malformed, and conflicting observations produce safe, explicit outcomes.
- No single third-party report can independently declare a provider outage.
- Offline fixtures cover normal, degraded, outage, recovery, stale-data, and conflicting-source scenarios.
- Retry and queue policies are bounded, jittered, idempotent, and tested against retry storms.
- API quota exhaustion is not misclassified as provider unavailability.
- Status changes cannot bypass FSA authorization gates or trigger high-impact operations.
- Dry-run mode produces an auditable explanation for every defer/allow decision.
- GitHub and GitLab adapters share the normalized model without erasing provider-specific details.

## Source assessment and limitations

- GitHub Status: primary source for GitHub's own public incident and component reporting.
- StatusGator: supplementary independent aggregation and user-report signal; freshness and methodology should be recorded.
- Zen van Riel article: useful as a design prompt, but not sufficient evidence for precise platform-wide commit volumes, incident counts, or causal attribution. Validate quantitative claims against GitHub engineering/status publications before using them in capacity planning.

The objective is not to make FSA stop whenever GitHub has an incident. It is to make FSA **aware, bounded, explainable, and resilient**: continue safe local work, pause or slow only the operations affected, and recover without creating a second incident through uncontrolled retries or agent-generated load.

## Downdetector MCP integration proposal

Evaluate [downdetector-mcp](https://github.com/Interested-Deving-1896/downdetector-mcp) as a supplementary, read-only outage-observation adapter. Its README describes a `downdetector` tool with required `serviceName` and optional regional `domain` parameters. It reports public data without authentication and notes rate limits, service-name matching, and intermittent availability. These are documented capabilities, not independently verified runtime guarantees.

- Keep the MCP server independently maintained; prefer a versioned adapter contract over copying its implementation into FSA. Verify licensing, supported versions, output shape and permitted use before integration.
- Preserve source, region, service, observation time, freshness and confidence. Treat missing, stale, malformed or unavailable results as unknown, not healthy.
- Correlate crowd reports with official provider status, StatusGator and FSA's own operational telemetry. A crowd signal alone must not declare a confirmed provider outage or authorize an action.
- Start with deterministic offline fixtures for regional differences, conflicting sources, rate limits, unavailable responses and recovery. Avoid requiring a live MCP server for ordinary tests.
- Apply bounded polling, caching, request budgets and backoff; do not bypass provider access restrictions. Make live collection opt-in and subject to FSA authorization.
- Evaluate an optional MCP transport adapter and a normalized provider interface for GitHub, GitLab and other supported services. Keep provider-specific limitations visible.
- Require separate approval for live collection and enforcement; no source signal can bypass the global authorization gate.

### Additional acceptance criteria

- A fixture can represent Downdetector observations independently of official incident state.
- Regional crowd reports retain their region and cannot silently become global outages.
- Adapter failure or throttling produces an explicit unknown observation without retry storms.
- Offline policy evaluation remains available without network access or an MCP server.
- Source provenance and source disagreements remain visible in the health snapshot.

## Offline implementation status

The PR now includes a first, deliberately narrow implementation slice:

- `scripts/platform-health-engine.py` evaluates normalized observations without network access or provider credentials.
- `schemas/platform-health-snapshot.schema.json` defines the versioned input snapshot.
- `tests/test_platform_health_engine.py` covers official degradation, stale data, conflicting official observations, secondary signals, regional Downdetector reports, and the invariant that high-impact operations are never authorized.
- `tests/fixtures/platform-health/downdetector-regional-conflict.json` records an official-operational / regional-crowd-degraded fixture.

Run the evaluator with:

```bash
python3 scripts/platform-health-engine.py tests/fixtures/platform-health/downdetector-regional-conflict.json
```

Run its focused tests with:

```bash
python3 -m pytest -q tests/test_platform_health_engine.py
```

This is an offline policy evaluator, not a live source adapter or workflow gate. The evaluator preserves crowd/aggregator observations as evidence, but only fresh official observations determine the provider policy mode. With no fresh official observation it returns `unknown` and defers non-urgent provider writes. It always denies high-impact operations.

### Remaining implementation boundary

Not implemented or activated in this PR: GitHub/GitLab/Downdetector live polling; StatusGator transport; source authentication or licensing review; persistent queue and concurrency integration; scheduler/workflow enforcement; GitLab-specific mapping; operational dashboards; alert delivery; and live end-to-end tests. These require additional adapter-specific contracts, environment credentials or provider approvals, and separately authorized activation. Do not describe the engine as production-ready until those stages are complete.

