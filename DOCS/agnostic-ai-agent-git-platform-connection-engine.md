# Agnostic AI Agent Git-Platform Connection Engine

## Purpose and distinction

The Agnostic AI Agent Git-Platform Connection Engine is the agent-facing orchestration layer that turns a verified agent identity and a bounded task intent into a short-lived, auditable Git-platform session plan.

It is not another Git provider client. The ownership boundaries are:

- **#1149 Agnostic Git Platform Connector Engine** — provider API adapters, transport, native semantics, and operation-level provider capability evidence.
- **#1877 Agnostic Admin Git-Platform Connection Engine** — administrative repository configuration and protected-setting operations.
- **#1410 Agnostic Git Platform Tracking Engine** — provider-state observation and longitudinal tracking.
- **#1011 Global Authorization Gate** — sole authority for operation-bound authorization decisions.
- **#1032 Agent Accountability & Review Governance** — accountable human and independent review evidence.
- **#1136 Workflow Dispatch Engine** — workflow dispatch and run tracking.
- **#1168 / #1175** — canonical engine registration and real workflow bindings.

This engine consumes those owners' contracts. It does not replace them.

## Existing-code audit

The following is a bounded source/issue audit, not a claim that every repository call site or live adapter has been exhaustively traced.

| Area | Existing evidence | Finding / gap |
|---|---|---|
| Provider connector | #1149 is an open proposal describing GitHub, GitLab, Gitea, Forgejo and Codeberg adapters, shared transport, capability reporting and migration from existing helpers. | Contract and migration are not proof of qualified live provider adapters. |
| Legacy adapter | \`scripts/includes/platform-adapter.sh\` supports platform-specific API setup and Git clone/push URL construction. It reads \`PLATFORM_TOKEN\` / legacy token variables and constructs credential-bearing clone prefixes. | It is legacy integration code, not a safe agent-session boundary; credential handling and API-vs-Git permissions must remain separate. |
| Tracking | #1410 and the current domain-engine manifest contain pending/partial tracking/state-normalization records. | No complete live tracking lifecycle or verified provider-state session authority is established. |
| Authorization | #1011 remains the only authorization authority. Recent work is explicitly adding fail-closed containment for additional FSA API and workflow writer paths. | A connector permission or a local "allow" flag is not an authorization decision. No local engine code may mint one. |
| Agent accountability | #1032 defines accountable human ownership, exact-head evidence and independently verified review records; its described subsystem is report-only. | An agent session cannot self-approve, satisfy human review, or prove accountability by caller-supplied fields. |
| Agent skills | \`scripts/agent-skills.py\` validates local skill packages, metadata, paths and package bounds. | Skill discovery is not a trusted agent identity source and repository-provided skill text is untrusted input. |
| Workflow binding | #1175 requires explicit engine-to-workflow bindings and distinguishes validation-only tests from operational management. | This offline implementation has no operational workflow binding and no Full Pipeline membership. |
| Admin connection | Draft PR #1877 adds a distinct offline admin configuration planner and protected-setting contract. | It is not an agent-facing connection/session manager and does not implement live provider adapters. |

## Architecture

\`\`\`text
AI agent / FSA-AI caller
        |
        | verified identity + typed task intent
        v
Agnostic AI Agent Git-Platform Connection Engine
        |
        +-- validate target and operation scope
        +-- intersect request with provider capability evidence
        +-- validate externally issued #1011 evidence (never mint it)
        +-- create expiring, redacted, non-executable session plan
        |
        +--> #1149 provider connector (provider operations)
        +--> #1011 authorization gate (decision authority)
        +--> #1032 accountability evidence (human/review governance)
        +--> #1410 tracking (provider state observations)
        +--> #1175 / #1136 workflow binding and dispatch owners
\`\`\`

## Offline implementation

\`scripts/agnostic_ai_agent_git_platform_connection_engine.py\` currently supports only deterministic planning from caller-supplied, already verified input snapshots.

It:
- requires a verified identity envelope with issuer, subject and agent ID;
- binds a normalized, credential-free HTTPS provider origin and immutable repository ID;\n- rejects provider URLs containing paths, queries, fragments, embedded credentials or non-HTTPS schemes;
- accepts only a fixed read-only / plan-only operation allow-list;
- rejects incomplete, stale, future-dated or target-mismatched capability snapshots;
- intersects requested operations with \`supported\` / \`read_only\` capability states;
- optionally validates externally issued authorization evidence against exact agent, provider, repository, operation set, request digest and expiry;
- produces a deterministic SHA-256-bound session plan with a bounded TTL;
- hard-codes \`execution_enabled=false\`, \`mutation_enabled=false\`, \`provider_calls=0\`, and \`side_effects=none\`.

The \`verified=true\` field is a trust-boundary assertion from the caller, not cryptographic verification performed by this offline module. A future identity adapter must verify the issuer, token/signature, audience, subject and runtime binding before constructing that input. Tests demonstrate planner behavior, not a live identity system.

## Explicitly unsupported

No provider HTTP client, credential retrieval or broker, PAT/App key storage, shell or Git execution, workspace/runner creation, branch/ref write, push, PR creation, workflow dispatch, approval, merge, admin settings write, mirror propagation, release, deployment, or production activation is implemented.

The session plan is not a bearer credential and does not itself authorize provider operations. Provider reads must be performed by #1149 under the connected principal's actual permissions and applicable policy. Any future write path must be a separately reviewed extension with fresh operation-bound #1011 authorization, exact-head/precondition checks, and independent provider read-back.

## Lifecycle and integration gaps

- Engine lifecycle: **pending**.
- Provider adapter: missing; #1149 owns it.
- Trusted identity adapter: missing.
- Credential injection: missing; no credential values are accepted or stored.
- Live #1011 decision resolver: missing; supplied evidence is validation-only.
- #1032 accountable-human/review integration: not implemented.
- Canonical #1168 registration: pending acceptance of the manifest contract.
- #1175 operational workflow binding: missing.
- Full Pipeline membership: not claimed.
- Exact-head hosted CI and independent human review: required before promotion.

## Run offline

\`\`\`bash
python3 scripts/agnostic_ai_agent_git_platform_connection_engine.py request.json capability-snapshot.json
python3 -m pytest tests/test_agnostic_ai_agent_git_platform_connection_engine.py -q
\`\`\`

The command reads only the two local JSON files supplied by the operator and prints a non-executable plan. Do not place secrets or credential values in either file.
