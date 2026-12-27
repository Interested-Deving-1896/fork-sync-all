# Agnostic Current Disposition Engine

## Status and intent

This is the architecture and contract proposal for a provider-neutral **Agnostic Current Disposition Engine** (ACDE). It establishes an evidence-backed, time-bounded view of what is currently true about a managed resource and what disposition is justified. This first milestone defines the contract and schema only; it does not claim a runtime evaluator, persistent state store, provider collector, or enforcement integration is implemented.

## Purpose

FSA manages repositories, forks, imports, mirrors, groups, workflows, pull/merge requests, CI runs, dependencies, agent tasks, and operational incidents across more than one forge. Their states are related but not interchangeable. ACDE provides a common, auditable answer to:

- What resource and scope are being assessed?
- What is known, unknown, stale, conflicting, or unverified?
- Which evidence supports each assertion, and how authoritative and fresh is it?
- What is the current disposition, what action is recommended, and what must be deferred?
- What changed since the previous assessment, and why?

“Disposition” is an assessment, not an authorization. ACDE must never convert an observation or recommendation into permission to perform a protected operation.

## Core concepts

### Resource identity

Every assessment identifies a resource by a stable, provider-qualified identity: provider, resource type, canonical locator or provider ID, and optional tenant/organization context. Names and URLs alone are not guaranteed to be unique. Cross-forge equivalents are linked by explicit relationship records, not guessed from matching names.

### Evidence and provenance

Each evidence item records:

- source/provider and source class (official, authenticated provider API, local validator, independent aggregator, human assertion, or derived);
- observation time, source-reported time where available, and freshness limit;
- resource scope and the exact claim supported;
- source reference, adapter/version, and collection result;
- authority, confidence, and limitations.

Raw secrets, authorization headers, credentials, and unnecessary private payloads must never enter the snapshot. Evidence from different source classes remains distinct. A crowd report cannot become an official provider state; a successful API read cannot prove that a workflow completed successfully.

### State dimensions

Do not collapse unrelated facts into a single green/red status. Maintain separate dimensions where applicable:

- existence and identity;
- lifecycle (active, archived, deleted, unknown);
- synchronization (in-sync, drifted, diverged, pending, unknown);
- CI/validation (passing, failing, pending, skipped, unknown);
- provider/service availability;
- policy and authorization;
- capacity/quota;
- security/compliance;
- ownership and review state.

Each dimension may be unknown independently. Stale or conflicting evidence must remain visible and cannot be silently coerced to healthy.

### Disposition vocabulary

The initial normalized disposition vocabulary is:

- `proceed_read_only`: evidence supports safe observation, planning, or local validation;
- `proceed_within_existing_authorization`: a separately authorized, low-impact operation may be planned, subject to all existing gates;
- `defer`: wait for a dependency, recovery, quota, review, or freshness condition;
- `investigate`: evidence is incomplete, contradictory, or anomalous;
- `escalate_for_human_decision`: policy or impact requires explicit human direction;
- `blocked`: a known hard constraint prohibits the proposed operation;
- `unknown`: insufficient trustworthy evidence to decide.

A disposition must include its scope, reason codes, supporting and contradicting evidence references, assessment timestamp, expiry/freshness, and the next reassessment condition.

## Evaluation rules

1. Evaluate each resource and operation scope independently; do not infer global health from one component.
2. Prefer authoritative evidence for the specific claim, but preserve conflicting observations and their provenance.
3. Treat missing, stale, malformed, future-dated, or out-of-order evidence as unknown or invalid—not as healthy.
4. Separate observed facts, derived conclusions, recommendations, and authorization decisions.
5. Apply conservative defaults when evidence is ambiguous; preserve offline/read-only work where safe.
6. Make evaluation deterministic for a fixed input snapshot, policy version, and engine version.
7. Record reason codes and evidence references for every nontrivial decision.
8. Never mutate provider resources during assessment.

## Relationship to existing FSA capabilities

ACDE should consume and reconcile, not replace, existing specialist systems:

- platform health and agent-load resilience: provider incidents and capacity signals;
- forge-capacity governor: runner admission and capacity observations;
- quota reserve / queue manager: API quota and queue state;
- AI-agent compute-budget governor: provider-native budget observations;
- fork/import/mirror synchronization: source and destination revisions and drift;
- CI and validation workflows: run conclusions and skipped/failed states;
- #1011 Global Authorization Gate: authoritative authorization boundary.

Specialist systems remain authoritative for their own domain. ACDE aggregates their versioned outputs with provenance and does not duplicate their enforcement logic.

## Contract and lifecycle

The initial JSON Schema is `schemas/current-disposition-snapshot.schema.json`. A snapshot is an immutable assessment record. A later persistence layer may retain an append-only history and materialize the latest snapshot per resource/scope. Corrections should create a new assessment referencing the superseded one rather than rewriting history.

The eventual runtime should expose a pure offline evaluator first. Provider adapters and persistent storage are separate layers and must be opt-in, read-only, and tested with deterministic fixtures before any workflow consumes decisions.

## Safety boundary

ACDE cannot grant or broaden authorization. In particular, it cannot authorize merges, releases, deployments, protected workflow dispatches, token or credential changes, production activation, mirror propagation, or other high-impact/live operations. Such actions remain subject to #1011, explicit operation-specific authorization, required checks, and independent review. A “proceed” disposition means only that the observed state does not itself require deferral; it is not an execution command.

## Delivery stages

1. Contract, schema, vocabulary, and fixtures.
2. Offline deterministic evaluator and unit tests.
3. Read-only adapters for selected authoritative sources.
4. Append-only snapshot history and reconciliation/diff reporting.
5. Shadow-mode consumers that report proposed dispositions without changing workflow behavior.
6. Narrow, explicitly authorized integrations with existing gates; never bypass #1011.
7. Provider parity, operational metrics, and independent review.

## Acceptance criteria

- Every assertion has provenance, scope, timestamps, and freshness semantics.
- Unknown and conflicting states remain explicit.
- Re-evaluation of identical inputs is deterministic.
- Derived conclusions are distinguishable from source observations.
- No provider writes, dispatches, or protected operations occur in the evaluator.
- No recommendation can grant authorization or bypass specialist governors.
- Tests cover stale, missing, conflicting, malformed, future-dated, and out-of-order evidence.
