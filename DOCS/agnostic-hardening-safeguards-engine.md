# Agnostic Hardening & Safeguards Engine

**Status:** proposal / read-only design foundation  
**Tracking issue:** [#1537](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1537)  
**Lifecycle:** pending; not registered as operational  
**Initial mode:** offline and read-only

## Purpose

The Agnostic Hardening & Safeguards Engine (AHSE) evaluates whether FSA and explicitly registered components have evidence-backed security, automation-safety, resilience and operational-hardening controls. It reports gaps and prepares reviewable remediation plans. It does not grant authorization or perform protected changes.

## Ownership boundaries

| Concern | Canonical owner | AHSE relationship |
|---|---|---|
| Protected-operation policy and authorization | #1011 Global Authorization Gate | Consume policy decisions/evidence; never authorize |
| Mutation-writer discovery and gate coverage | #1352 Writer-Boundary Coverage | Consume coverage; do not duplicate writer graph |
| Mutation lifecycle and execution coordination | #1240 FSA Mutations Engine | Submit reviewed plans through its contract |
| Identity, credentials, provider and runner contracts | #905 / FSA-API / UAAPI | Consume typed capability and scope evidence; never read secret values |
| Secret detection and redaction | #1313 API-Key Redaction Engine | Verify coverage and safe integration; do not create another redactor |
| Exact-SHA check classification | #1481 Commit Checks & Status Engine | Consume normalized check evidence |
| Engine registry | #1168 | One pending registration after canonical schema/path is accepted |
| Workflow bindings and management | #1175 | Bind only to a real, validated entrypoint |
| Self-operation lifecycle | #962 | Compose audit stages through its lifecycle |
| Provenance and durable evidence | #1237 and existing journal/observability owners | Emit references; do not create a parallel journal |

## Control domains

1. Workflow and action hardening: least-privilege permissions, trigger exposure, reusable-workflow trust, immutable action pins and secret inheritance.
2. Credential hygiene: identity/scope/ownership/expiry evidence and redaction coverage. Secret values are never collected or emitted.
3. Mutation safety: writer coverage, dry-run dominance, exact target binding, force/prune/delete controls, bounded retries, concurrency and postcondition verification.
4. Repository governance: branch/ruleset protection, review gates, environment approvals and bypass evidence when authoritative read access exists.
5. Supply chain: dependency/SBOM/vulnerability/provenance coverage, artifact integrity and publication boundaries.
6. Resilience: pagination, transport errors, quotas, idempotency, loop prevention, checkpoint/restart, backup/restore and ambiguous-outcome recovery.
7. Evidence hygiene: redaction, provenance, freshness, coverage accounting and data minimization.
8. Provider parity: capability gaps and native provider semantics, without assuming GitHub/GitLab/Gitea equivalence.

## Finding contract (design)

Every finding should bind to:
- stable finding and control IDs, schema/policy version;
- provider/instance and full repository/project identity;
- exact ref, commit, blob and line range where available;
- observation timestamp, evidence freshness and provenance references;
- applicability, severity, status and confidence/limitations;
- coverage state and explicit unknown/inaccessible/stale/unsupported reasons;
- owning subsystem, dependency and remediation guidance.

Allowed states include `pass`, `finding`, `blocked`, `unknown`, `inaccessible`, `stale`, `unsupported`, and `not_applicable`. Incomplete or inaccessible mandatory evidence cannot become `pass`. A clean scan is not proof of absence of risk.

Evidence maturity must remain explicit: design-only, statically observed, unit/contract tested, sandbox verified, live verified, or independently verified remediation. These states are not interchangeable.

## Evaluation lifecycle

```text
discover existing evidence producers
  -> normalize revision-pinned observations
  -> evaluate versioned controls deterministically
  -> report findings, unknowns and coverage gaps
  -> produce ordered, target-bound remediation proposals
  -> route proposals to owning subsystem for review
  -> use #1011 and #1240 for any separately authorized protected change
  -> independently verify remediation against fresh evidence
```

The evaluator is read-only. It must not call provider write APIs, dispatch/cancel workflows, change settings, alter refs, rotate credentials, merge, deploy, publish, or propagate mirrors.

## Initial executable contract (offline only)

The first implementation is intentionally a bounded evaluator, not a provider scanner.
It consumes a caller-supplied, version-1 JSON evidence bundle and never performs network
requests, provider writes, workflow dispatches, credential reads, or settings changes.

- Evaluator: `scripts/ahse_evaluate.py`
- Input schema: `schemas/ahse-evidence-bundle.schema.json`
- Offline tests: `tests/test_ahse_evaluate.py`

Example:

```sh
python3 scripts/ahse_evaluate.py --input evidence-bundle.json --output ahse-report.json
```

The bundle pins provider, repository, ref, full commit SHA, evaluation time, and each
observation to the same exact target. Evidence references are bounded identifiers; common GitHub, GitLab, Slack, AWS, and API-key
prefix forms are rejected. Free-form observation payloads and credential values are not accepted. The evaluator
uses a fixed, versioned-in-code starter control catalog and explicit freshness windows.
Missing, duplicated, stale, inaccessible, unsupported, contradictory, or failed
mandatory evidence never becomes a pass. Only an explicit `not_applicable` observation
with a justification reference is treated as not applicable.

The initial catalog covers workflow permissions, immutable action pins, redaction
coverage, mutation-writer coverage, dry-run dominance, repository protection,
supply-chain provenance, and postcondition/recovery evidence. It is deliberately
not a complete security benchmark. Provider-specific evidence adapters, broader
control catalogs, FSA-API policy integration, and workflow bindings remain pending.

The evaluator's report is deterministic for identical inputs. Its exit code is zero
only when every catalog control is evidenced as `pass` or explicitly `not_applicable`;
non-ready reports remain useful evidence and return a nonzero status. This local
evaluation does not confer authorization or certify that a repository is secure.

## Required tests

Offline fixtures must cover at least:
- missing, stale, inaccessible, contradictory and partially paginated evidence;
- broad workflow permissions, unpinned actions and untrusted reusable-workflow inputs;
- secret-bearing logs/metadata and redaction failures without printing fixture secrets;
- dry-run bypass, force fallback, unregistered writers and authorization/target drift;
- retry storms, duplicate execution, loop cycles, lease races and ambiguous provider outcomes;
- partial completion, missing postcondition readback and untested rollback claims;
- provider capability differences and unsupported operations.

Tests must prove zero provider writes, deterministic output, redacted diagnostics and fail-closed treatment of unknown mandatory controls.

## Integration and lifecycle

- Reuse existing specialist scanners and evidence producers through typed adapters.
- Do not introduce a second scanner framework, authorization service, credential store, engine registry, scheduler, event bus, mutation executor, journal or dashboard.
- Keep the engine pending until #1168 establishes the canonical manifest contract and the engine is registered exactly once.
- Keep workflow binding absent/pending until #1175's binding requirements are met by a real entrypoint with truthful controls.
- Do not add AHSE to Full Pipeline merely because it exists. Any future stage requires explicit DAG membership, resource/timeout/retry/rehearsal/idempotency contracts and verification.
- Any live acceptance test or protected mutation requires separate exact-scope authorization.

## Safety exclusions

No automatic hardening changes, permission reductions, credential/token rotations or revocations, secret writes, branch-protection changes, privileged workflow dispatch/cancellation, PR merges, deployments, releases, mass remediation or downstream mirror writes.

## Related work

See [tracking issue #1537](https://github.com/Interested-Deving-1896/fork-sync-all/issues/1537) for the full ownership matrix, delivery sequence, acceptance criteria and linked specialist issues.
