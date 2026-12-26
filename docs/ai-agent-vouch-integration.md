# FSA AI-agent integration with Vouch

## Purpose

Connect provider-neutral AI-agent execution workflows to existing Vouch workflows
using attributable execution context, without creating a second identity,
reputation, trust, or authorization system.

## Consumers

- \`.github/workflows/opencode.yml\` — agent execution.
- \`.github/workflows/agent-budget-governor.yml\` — budget/admission context.
- \`.github/workflows/track-agent-costs.yml\` — session provenance.
- \`.github/workflows/vouch-onboard.yml\` — onboarding review.
- \`.github/workflows/vouch-manage.yml\` — human vouch management.
- \`.github/workflows/vouch-check-pr.yml\` — contributor PR trust gate.

## Trust boundaries

1. Agent identity, human sponsor, repository, workflow, and run ID are recorded
   as execution context. The bridge does not authenticate the agent or verify
   the sponsor.
2. Agent-generated evidence and recommendations are advisory, never a human
   vouch, approval, or trust credential.
3. Vouch registry, tier policy, maintainer review, and contributor checks remain
   authoritative for human trust decisions.
4. Agent identity is never substituted for the human contributor identity.
5. Missing or malformed context fails closed; it never upgrades trust or grants
   access.
6. FSA Global Authorization Gate #1011 remains the sole authority for protected
   operations. Agent identity or a vouch result cannot bypass it.

## Runtime

Run \`python3 scripts/ai-agent-vouch-bridge.py --agent opencode --principal LOGIN --repository OWNER/REPO --workflow WORKFLOW --run-id RUN_ID\`.

The bridge emits a redacted JSON observation and optional Actions summary. Its
state is always \`context_unverified\`; it does not read secrets, call providers,
mutate VOUCHED.td, issue tokens, dispatch workflows, or authorize operations.

## Future prerequisites

Authenticated agent/workload identity, verified sponsor relationship, signed
run attestations, provenance retention policy, explicit human review for trust
changes, and operation-bound #1011 authorization are separate security work.
