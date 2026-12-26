# Devin AI and Devin Bots integration

## Decision

Register **Devin** and **Devin Bots** as distinct provider surfaces in FSA's existing provider-neutral AI-agent ecosystem. They are not new FSA control planes and are not substitutes for existing Codex, Claude Code, GitHub Copilot, Cursor, Gemini CLI, or Ona integrations.

- **Devin** is the task-oriented coding-agent provider. Its documented surfaces include Devin Cloud sessions, Devin CLI, and Devin Desktop. The v3 Organization API exposes session lifecycle operations, session messages and attachments, Devin Review, repositories/indexing, playbooks, knowledge, automations, schedules, and usage/analytics endpoints.
- **Devin Bots** are persistent goal-oriented agents that can coordinate multiple Devin sessions and retain ongoing context. FSA lists the product as a separate capability/launch surface. The public API documentation index reviewed for this integration exposes session and automation/schedule APIs, but does not identify a first-class Bot create/read/update/delete API. FSA therefore does not claim direct Bot lifecycle API support; Bot setup and lifecycle remain provider-managed until Cognition documents a supported API.

## Existing FSA integration points

1. **AI-agent badges:** adds separate Devin and Devin Bots links for the existing README badge registry.
2. **Agent Skills:** adds Devin CLI to the existing provider-neutral Agent Skills registry. It discovers `.agents/skills`, `.devin/skills`, `.windsurf/skills`, and compatible shared locations; exports to `.devin/skills`.
3. **Cost and budget governance:** `config/agent-cost-profiles.yml` and `config/agent-budget.yml` are deliberately unchanged. Devin's provider-managed ACUs are not Ona OCUs and must not be converted using guessed rates or thresholds. Add a separate ACU-aware observation/admission adapter only after the official account/plan usage endpoints, permissions, freshness, and limits have been verified.
4. **Review and merge readiness:** FSA's AI Agent Reviewer and Human Reviewer / Merge-Readiness engines remain authoritative for review evidence and merge eligibility. Devin Review may contribute a provider-originated review observation, but it cannot independently satisfy FSA's required checks or authorize a merge.

## Proposed integration phases

### Phase 1 — provider metadata and portable skills (this PR)

- Register Devin and Devin Bots as separate badge/launch providers.
- Add Devin CLI to the existing Agent Skills provider registry using documented `.agents` and `.devin` locations.
- Add regression coverage for exporting a shared skill into `.devin/skills`.
- Document the API, security, and billing boundaries. No credentials or provider account required.

### Phase 2 — read-only API adapter (not implemented)

After a dedicated #1011 scope and a separate security review, implement an opt-in read-only adapter using Devin API v3 service-user credentials. Initial allowlist should be limited to reading organization sessions, session details/messages/attachments metadata, repository access/indexing status, and provider-reported usage/metrics where the service-user role permits. Use organization-scoped service users and least-privilege RBAC; keep `cog_` credentials in the approved secret store and never in repository files, workflow logs, PR bodies, or client-side configuration. Do not use personal access tokens as shared automation identity.

### Phase 3 — explicitly admitted session creation (not implemented)

A future session-creation adapter must require a human-approved FSA task envelope with repository allowlist, base/ref, objective, maximum runtime/ACU budget, network/MCP policy, output requirements, and expiry. Session creation is a provider-side write and is not enabled by this PR. Any `create_as_user_id` use requires explicit authorization and the provider's `ImpersonateOrgSessions` permission; it must not be inferred from the GitHub PR author.

### Phase 4 — Devin Bots and automation (not implemented)

Do not automatically create, edit, enable, schedule, or trigger Devin Bots/automations. A persistent Bot can initiate parallel sessions and may have access to external systems, secrets, schedules, and PR workflows. Before any activation, FSA must map Bot identity, owned goal, repository scope, child-session policy, trigger allowlist, budget cap, stop/pause control, audit evidence, and human escalation path to FSA's Global Authorization Gate #1011. Provider-side merge, deploy, release, or mirror capabilities must remain disabled unless separately authorized.

## Security and governance requirements

- FSA remains the control plane for identity mapping, authorization, task admission, policy, evidence, budget admission, and audit. Cognition remains the execution provider.
- Use a dedicated organization-scoped Devin service user with the minimum v3 permissions. Enterprise-wide service users inherit broader organization permissions; do not use them for a single-org integration unless necessary and separately approved.
- Keep provider repository grants narrower than the FSA repository inventory. Devin's connected GitHub integration may have its own organization-level permissions; do not assume it mirrors the initiating human's GitHub permissions.
- Default to draft PRs and human review. Require FSA CI/evidence gates and the existing Merge-Readiness Verdict before any merge eligibility decision.
- Treat session messages, generated diffs, attachments, review comments, and Bot memory as untrusted provider output. Apply secret redaction, provenance capture, size limits, and prompt-injection defenses before downstream use.
- No secrets, credentials, GitHub App installation changes, repository permission changes, external writes, live sessions, Bot creation, workflow dispatch, merge, deployment, release, or mirror propagation are performed by this integration PR.

## Official references

- [Devin product](https://devin.ai/)
- [Devin Bots](https://devin.ai/bots)
- [Devin API documentation index](https://docs.devin.ai/llms.txt)
- [Devin API v3 index](https://docs.devin.ai/_llms/en/api.txt)
- [Devin API authentication and service users](https://docs.devin.ai/api-reference/authentication.md)
- [Devin CLI skills overview](https://docs.devin.ai/cli/extensibility/skills/overview.md)

This PR is a metadata, portable-skills, documentation, and test integration only. It does not activate a Devin connection or authorize provider-side execution.


## GitHub repository Agents tab and mobile sessions

The supplied GitHub Mobile screenshots show the repository-level **Agents** entry and the **Agent sessions** view. These are GitHub's agent-session discovery and orchestration surfaces, not an FSA engine registry or proof that every registered provider is selectable there.

FSA should integrate with this surface through two distinct paths:

1. **Session observability:** correlate GitHub-visible agent sessions and their resulting branches/PRs with FSA task envelopes, repository identity, provider identity, CI evidence, and audit records. Keep this read-only until a dedicated GitHub API capability and #1011 scope are reviewed. Do not scrape the mobile UI or infer session state from screenshots.
2. **Agent launch/dispatch:** use GitHub's supported third-party coding-agent / agent-app mechanism only when the provider is explicitly listed or publishes a compatible GitHub Agent App. GitHub's current third-party coding-agent documentation lists Anthropic Claude and OpenAI Codex; it does not list Devin in the supported-agent list reviewed for this change. Therefore this PR does not claim that Devin or Devin Bots can currently be selected from the repository Agents dropdown. Provider metadata in FSA does not install, register, or enable an agent in GitHub.

GitHub documents that third-party coding agents must be enabled through user, organization, or enterprise Copilot policy, and that partner-agent enablement installs a corresponding GitHub App. Any such enablement, app installation, permissions, or session dispatch is an external privileged action and remains separately gated under FSA #1011. FSA must not repurpose or silently expand the existing FSA GitHub App installation to grant Devin or another provider additional access.

The desired end state is a unified FSA inventory and policy layer that can observe supported sessions across GitHub Agents, Devin Cloud/CLI/Desktop, Devin Bots, and other providers, while preserving provider-specific execution and billing boundaries. GitHub Actions minutes/Copilot AI credits, Devin ACUs, and other providers' units remain separate metering domains.

References:
- [GitHub third-party coding agents](https://docs.github.com/en/copilot/concepts/agent-capabilities/about-agents/about-third-party-coding-agents)
- [GitHub managing agent sessions](https://docs.github.com/en/copilot/how-tos/copilot-on-github/use-copilot-agents/manage-and-track-agents)
- [GitHub agent apps](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/use-agent-apps)
