# Agnostic FSA-as-Reviewer Engine

Status: pending/unregistered; offline-first, read-only, and report-only.

## Purpose

The Agnostic FSA-as-Reviewer Engine (`fsa-reviewer`) performs deterministic, revision-bound analysis of FSA and externally contributed pull requests or merge requests. It is FSA's own structured reviewer/analyzer, not an approval authority. It consumes immutable file snapshots and existing evidence; it does not fetch provider state itself.

## Separation of responsibilities

- **Contributor self-review** records the author's own substantive attestation.
- **Human Reviewer** records independent human review evidence.
- **AI Agent Reviewer** records bounded agent analysis and provenance.
- **FSA-as-Reviewer** performs deterministic repository/architecture/security/test/evidence analysis and emits findings, uncertainty, and remediation recommendations.
- **Independent human review** remains the only human approval authority required by repository policy.

FSA review reports are not inserted into the shared human/AI evidence classes and never count as independent human or AI review evidence. The engine cannot approve its own contribution, manufacture reviewer identities, or convert its report into authorization.

## Contracts and integration

- `schemas/fsa-reviewer-request.schema.json`: versioned offline request with repository identity, PR/MR ID, exact base/head SHAs, policy, contributor identities, immutable file snapshots, and existing reviewer evidence.
- `schemas/fsa-reviewer-report.schema.json`: versioned report-only output.
- `upstream_reports`: revision-bound report envelopes from the AI Agent Reviewer, Workflow Reviews, and PR-Event Safety capabilities. Reports are consumed as advisory findings only; stale, malformed, unavailable, or incomplete reports are surfaced as uncertainty and never become approval evidence.
- `scripts/fsa_reviewer.py`: deterministic analyzer. It verifies supplied file SHA-256 digests, applies conservative static rules for PR-event write permissions, pull_request_target secret references, checkout risk, and merge-writer patterns, then delegates evidence readiness to the existing `scripts/reviewer_evidence.py` contract. It also aggregates only completed upstream reports whose repository and exact base/head revision match the request.
- Existing #1031 evidence governance remains authoritative for shared evidence. #1011 remains the sole authorization gate; #962 lifecycle, #1168 registry, #1175 workflow binding, and #1572 workflow/PR-event safety remain authoritative integration dependencies.

The engine does not create a new registry, dispatcher, authorization gate, lifecycle journal, evidence store, provider adapter, or credential path.

## Fail-closed behavior

Malformed requests, unsupported schema versions, invalid policy, malformed file inventory, duplicate paths, digest mismatches, empty file inventory, stale/unbound/rejected review evidence and upstream reports, and missing obligations are reported as incomplete or uncertain. A clean result means only that no implemented rule matched within the supplied and integrity-checked scope; it is not proof of safety or approval.

Static rules are deliberately conservative and may produce false positives. They cannot fully resolve reusable workflow calls, expressions, permissions inheritance, branch/ref provenance, action supply-chain trust, dynamic shell behavior, generated code, or complete writer reachability. Those areas require broader workflow graph analysis and independent human review.

## Operating restrictions

No provider API calls, network access, workflow dispatch, secrets access, review requests/submissions/comments, approval, repository metadata/settings mutation, protected-branch write, merge, auto-merge, deployment, release, production activation, or mirror propagation. Every report explicitly sets `authorization: not_evaluated`, `approval_granted: false`, and `merge_permitted: false`.

## Offline validation

Run:

```sh
python -m unittest tests.test_reviewer_evidence tests.test_fsa_reviewer
python scripts/fsa_reviewer.py path/to/request.json
```

The tests cover adversarial PR-event inputs, secret references, checkout and merge-writer patterns, digest tampering, duplicate paths, malformed requests, exact revision binding, and non-authorizing output.

## Registration and activation gates

Remain pending/unregistered until canonical registration requirements under #1168 and workflow-binding requirements under #1175 are separately accepted. Do not enable workflow execution or provider integration until #1572 PR-event safety is independently accepted and the relevant #1011 authorization is explicit. This implementation authorization does not authorize a draft PR while the existing containment/independent-review prerequisites remain unmet.
