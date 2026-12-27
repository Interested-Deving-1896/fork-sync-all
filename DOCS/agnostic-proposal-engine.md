# Agnostic Proposal Engine

## Purpose

The Agnostic Proposal Engine (APE) is a provider-neutral intake and lifecycle
contract for proposals submitted to FSA. It gives proposals from repositories,
Git platforms, agents, users, and future integrations one normalized record
format and one review-oriented lifecycle.

APE is deliberately separate from FSA execution engines. It can validate a
proposal and prepare a deterministic transition plan; it does not implement
the requested change or authorize another engine to do so.

## Lifecycle

`submitted → validated → needs_review → accepted`

Alternative terminal or holding states are `rejected`, `deferred`, and
`superseded`. A deferred proposal may be resubmitted. Accepted proposals may
be superseded, but an accepted state is not an execution signal.

The transition planner reports whether a transition is permitted by the
contract. It does not persist state or perform the transition. Human review is
required for disposition decisions.

## Contract and implementation

- Schema: `schemas/agnostic-proposal-v1.schema.json`
- Offline validator/planner: `scripts/agnostic_proposal_engine.py`
- Tests: `tests/test_agnostic_proposal_engine.py`
- Synthetic example: `tests/fixtures/agnostic-proposal.example.json`

Example:

```bash
python3 scripts/agnostic_proposal_engine.py validate tests/fixtures/agnostic-proposal.example.json
python3 scripts/agnostic_proposal_engine.py plan-transition needs_review accepted
```

## Security and authorization boundary

- A proposal is untrusted input, not an instruction to an agent or workflow.
- The authorization object is fixed to unevaluated, not granted, and no grant
  reference. FSA #1011 remains the governing authorization gate.
- Execution and dispatch fields are fixed to false.
- Provider credentials, arbitrary executable payloads, runtime endpoints, and
  tool invocations are not part of the v1 schema.
- Evidence is descriptive and carries an explicit trust label. A reference or
  digest does not make evidence trustworthy.
- Validation and planning are offline and read-only. They do not call GitHub,
  GitLab, BDFS, an AI provider, or any other external service.
- The engine does not create issues or PRs, modify repositories, trigger
  workflows, change labels, or update proposal status.

## Relationship to existing FSA systems

APE complements, rather than replaces, the existing upstream workflow proposal
workflow. That workflow discovers candidate upstream GitHub Actions workflows
and opens draft PRs under its own controls. APE provides a general-purpose
record and review contract that can later be adopted by that workflow and
other proposal-producing subsystems through separately reviewed adapters.

FSA remains the control plane. Proposal producers may submit records; consumers
must independently revalidate provenance, policy, current repository state,
and authorization before any separately authorized operation. APE itself never
grants capabilities.

## Future qualification gates

Before persistent or automated adoption, add:
1. a durable proposal store with tenant/repository ownership and concurrency control;
2. authenticated producer identity and anti-spoofing checks;
3. independent reviewer identity and auditable disposition;
4. policy-service integration that evaluates current FSA #1011 authorization;
5. append-only audit events and retention controls;
6. adapter-specific integration and replay/idempotency tests;
7. explicit authorization for any workflow that writes or dispatches.

Until those gates are independently implemented and reviewed, this release is
an offline contract and planner only—not a production proposal service.
