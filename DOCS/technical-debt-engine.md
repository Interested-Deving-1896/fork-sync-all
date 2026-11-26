# Technical Debt Engine

## Purpose

The Technical Debt Engine gives FSA a provider-neutral, evidence-backed way to
discover, describe, prioritize, govern, and track technical debt across the
repositories and systems it manages. It makes the cost and risk of deferred
engineering work visible without treating every shortcut as a defect.

Technical debt is a trade-off, not a synonym for bad code. Deliberately accepted
debt is valid only when its rationale, accountable owner, and review date are
recorded. Unowned or unreviewed debt must not silently become permanent.

## Engine responsibilities

1. Discover candidate debt from admitted evidence sources: static analysis,
   dependency and vulnerability reports, test gaps, architecture reviews,
   operational incidents, performance measurements, documentation drift,
   accessibility findings, and human reports.
2. Normalize findings into one provider-neutral record with stable identity,
   affected repository/component, evidence provenance, and timestamps.
3. Classify by category, scope, lifecycle state, and confidence.
4. Prioritize using transparent, configurable heuristics that expose impact,
   urgency, recurrence, and remediation effort separately.
5. Govern accepted, deferred, blocked, and resolved decisions with named
   accountability and review/verification evidence.
6. Plan remediation as proposed work items, linked to existing issue/PR systems
   rather than creating a parallel task tracker.
7. Verify a claimed reduction using fresh tests, measurements, or review
   evidence. Closing a record is not itself proof that the debt was repaid.
8. Report portfolio trends, stale decisions, risk concentration, and evidence
   coverage without presenting unknown data as healthy.

## What belongs elsewhere

The engine is an aggregator and governance layer, not a replacement for
CodeQL, Dependabot, linters, test coverage, performance profilers, or other
specialist scanners; the existing Dependency Risk Audit; issue, PR, commit,
repository, workflow, and mirror engines; canonical authorization; or
Monitoring & Observability collectors and the Dashboard read model.

It consumes findings through versioned adapters and retains source provenance.
It must not duplicate scanners or create a competing task tracker.

## Common record contract

Each record has a stable ID, title, description, category, scope, evidence
references, owner, lifecycle status, discovery date, and separate 1–5 values
for impact, urgency, recurrence, and estimated remediation effort.

Accepted debt additionally requires a rationale, the identity or role accepting
the trade-off, and a future review date. Resolved debt requires independent
resolution evidence. Deferred or blocked work must retain its reason and next
review point in the full production contract.

The initial checked-in JSON inventory is deliberately empty. A record is not
created from a guess, a TODO string, or an unverified scanner result.

## Prioritization

The initial offline prototype reports a transparent triage heuristic:

    impact × urgency × recurrence ÷ effort

It is not a financial estimate, an objective quality score, or a merge gate.
The four input dimensions remain visible so teams can challenge assumptions.
Future portfolio prioritization may incorporate blast radius, exploitability,
service criticality, confidence, age, and remediation dependencies, but only
with documented definitions and calibrated evidence.

## Lifecycle

    discover → validate → normalize → classify → prioritize → decide
             → plan → remediate → verify → record

Lifecycle evidence should reuse FSA's existing governance and state systems:
- #1011 for authorization of repository/provider mutations;
- #962 for operation lifecycle evidence;
- #1126 for checkpoints and resumability;
- #1029 for stack/dependency graph relationships.

These integrations are requirements, not claims that the full lifecycle is
already implemented by this MVP.

## Safety and trust

- Read-only inventory and reporting are the default.
- No automatic source edits, issue creation, PR creation, dependency upgrades,
  workflow dispatches, merges, releases, or mirror writes in the initial phase.
- Scanner output is untrusted input. Validate schema, provenance, freshness,
  repository identity, and completeness before it affects a portfolio score.
- Preserve unknown, stale, partial, inaccessible, and conflicting states.
- Never equate an empty scan with zero debt unless the source proves complete
  coverage for the declared scope and time window.
- Remediation requires an immutable target-bound plan and canonical FSA
  authorization; force flags cannot bypass dry-run or policy.
- Never expose secrets or sensitive source excerpts in reports.

## Initial implementation

The first implementation is an offline inventory validator and report:
- config/technical-debt.json is the versioned inventory.
- scripts/technical_debt.py validates records and emits a stable priority
  report; it performs no network access or repository mutation.
- tests/test_technical_debt.py covers schema, duplicate identity, evidence,
  scoring, accepted-debt review, and resolution evidence.

It does not yet discover findings from repositories, synchronize issues,
track time-series trends, provide UI surfaces, or execute remediation.

## Delivery phases

1. Inventory contract: schema, explicit decisions, offline validation,
   deterministic report, regression tests.
2. Evidence adapters: consume existing security, dependency, quality, testing,
   operations, documentation, accessibility, and architecture evidence without
   duplicating those tools.
3. Portfolio read model: repository/component rollups, provenance, freshness,
   completeness, unknown states, and trends.
4. Planning integration: link findings to existing issues/PRs and FSA
   checkpoints; avoid a duplicate backlog.
5. Guarded remediation: propose changes through normal branches and PRs,
   require canonical authorization, verify postconditions, and retain audit
   evidence.
6. Operator surfaces: expose the same read model through workflows, CLI, TUI,
   GUI, Web UI, and Dashboard Engine.

## Definition of done

The engine is production-ready only when source coverage is explicit and
complete, records are deduplicated with stable identity, decisions are auditable,
scores are explainable, stale evidence is visible, all surfaces share one
contract, remediation is authorized and verified, and offline plus protected
end-to-end tests prove the full lifecycle. The current MVP is not yet at that
threshold.
