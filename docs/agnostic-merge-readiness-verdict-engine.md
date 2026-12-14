# Agnostic Merge-Readiness Verdict Engine

Stable ID: merge-readiness-verdict  
Implementation slice: offline, deterministic, read-only  
Tracking authorization: FSA #1011

## Purpose

AMRVE evaluates whether the evidence supplied for one pull request satisfies a declared merge-review checklist. It is a verdict and evidence-reporting capability, not a merge tool, approval bot, authorization service, or replacement for GitHub branch protection.

The positive verdict is ready_for_merge_review: supplied evidence supports presenting the PR for a human/authorized merge decision. It does not assert that a merge is permitted or execute one.

## Ownership and reuse

- #1011 is the only authorization authority. AMRVE never grants permission.
- #1168 owns the canonical engine registry; #1175 owns workflow bindings.
- #962 owns the full discover/plan/authorize/execute/verify/reconcile lifecycle.
- #1545/#1546 own general end-to-end readiness and gap reconciliation. AMRVE reuses their evidence-first and coverage-aware semantics for the narrower PR merge-review domain.
- Existing CI, review, branch/ref, and provider collectors remain authoritative for their own observations. This offline slice consumes supplied snapshots; it does not duplicate collectors.

## Inputs and verdicts

Input is a JSON snapshot described by schemas/merge-readiness-verdict.schema.json; the emitted report is described by schemas/merge-readiness-verdict-report.schema.json. Each PR is assessed independently and is bound to repository identity, PR number, base/head refs and full commit SHAs, evaluation time, and evidence provenance. Required-check items and the review inventory must each carry the exact assessed head SHA; absent or mismatched per-item provenance is indeterminate, never inferred from the enclosing snapshot.

Verdicts:
- ready_for_merge_review: every required criterion in the supplied complete snapshot is satisfied by fresh, exact-head evidence.
- not_ready: no hard blocker was observed, but one or more required checks remain pending/skipped or the approval threshold is not met.
- blocked: a conflict, failed/cancelled required check, change-request review, unresolved thread, closed PR, unsatisfied supplied policy, or declared dependency blocker exists.
- draft: the PR is explicitly draft.
- indeterminate: coverage, required-check inventory, review policy, mergeability, evidence freshness, exact-head binding, or policy evidence is unknown/incomplete/stale.

A missing required-check set, unknown approval requirement, unknown unresolved-thread count, review inventory not bound to the exact head SHA, missing per-check head SHA, or unknown branch-protection/ruleset evidence cannot produce a positive verdict. Skipped checks are not passes. A green check or GitHub mergeable flag alone is insufficient.

## Usage

    python scripts/merge_readiness_verdict.py --input assessment.json
    python scripts/merge_readiness_verdict.py --input assessment.json --format markdown
    python -m unittest tests.test_merge_readiness_verdict

Exit code 0 means the snapshot was evaluated, not that any PR is ready. Exit code 2 means the input is invalid. The report includes a deterministic SHA-256 digest and explicitly states that it is read-only, non-authorizing, and performed no merge.

## Current limitations

- No live GitHub/GitLab API collection, pagination, branch-protection query, or ruleset inspection is included.
- Completeness is asserted by the supplied collector's coverage declaration; this evaluator cannot prove the collector inspected every source.
- No registry registration or workflow binding is included.
- No approval, review request, PR update, merge, auto-merge, ref write, dispatch, credential access, deployment, release, or mirror propagation is implemented.
- The 453 open-PR count shown in the GitHub mobile repository view is a user-provided point-in-time observation, not a scan result from this evaluator. A complete assessment of that population requires a pagination-complete read-only collector and coverage evidence.


## Review handoff engines

AMRVE is the evidence verdict foundation. Two downstream review capabilities consume its output without creating a second authorization authority:

- [Agnostic Ready For Merge Review By Human](agnostic-ready-for-merge-review-human.md) prepares a revision-pinned evidence packet and decision checklist for a human maintainer. It does not submit a review or count as an approval.
- [Agnostic Ready For Merge Review By AI Agent](agnostic-ready-for-merge-review-ai-agent.md) runs bounded, read-only analysis against an exact diff and emits cited findings, coverage, limitations, and agent metadata. It cannot approve, request changes, or merge.

Their machine-readable contracts are:
- [Human review packet schema](../schemas/human-merge-review-packet.schema.json)
- [AI review report schema](../schemas/ai-merge-review-report.schema.json)

The intended flow is AMRVE evidence assessment → human review packet + independent AI analysis → human decision → separate #1011 authorization and provider operation, if explicitly permitted. AI output never substitutes for a human approval.

## Executable review handoff

The offline handoff implementation is in `scripts/merge_review_handoff.py`:

    python scripts/merge_review_handoff.py human-packet --input human-packet-input.json
    python scripts/merge_review_handoff.py ai-consolidate --input ai-agent-reports.json

Human packet generation verifies that the AMRVE report is non-authorizing and that the PR base/head SHAs still match. AI report consolidation verifies repository/PR identity and exact base/head/diff digests, deduplicates findings, preserves severity disagreements, and returns indeterminate for incomplete coverage. Both outputs explicitly prohibit approvals and merges. See `tests/test_merge_review_handoff.py` for offline regression coverage.

This is an executable offline interface, not a live collector or autonomous model launcher. It does not call GitHub, dispatch workflows, invoke an external AI provider, or execute PR code.
