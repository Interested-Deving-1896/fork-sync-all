# Agnostic Ready For Merge Review By Human Engine

Stable ID: ready-for-merge-review-human  
Role: human decision-support and review-packet engine  
Depends on: Agnostic Merge-Readiness Verdict Engine (AMRVE)  
Authorization authority: FSA Global Authorization Gate #1011

## Purpose

Prepare a complete, traceable review packet for a human maintainer after AMRVE has evaluated the supplied PR evidence. The engine organizes facts, unresolved questions, risk summaries, changed-file inventory, CI/review/policy evidence, dependency status, and explicit decision choices.

It does not approve, request changes, submit a GitHub review, merge, enable auto-merge, or authorize any mutation.

## Required input

- One AMRVE report with repository, PR number, base SHA, head SHA, evaluation time, verdict, blockers, missing evidence, and evidence references.
- A revision-pinned PR metadata/diff inventory and changed-file list.
- Current review-thread and check summaries, with source timestamps and provenance.
- Applicable policy/ruleset evidence, or an explicit unknown state.
- Optional maintainer-provided review checklist and risk classification.

Every evidence item must be tied to the assessed head SHA or explicitly marked as base/policy context. If the PR head changes, the packet is stale and must be regenerated.

## Output

A human-readable and machine-readable review packet containing:
1. PR identity and exact base/head SHAs.
2. AMRVE verdict and its limitations.
3. Change summary and file-by-file review map.
4. Required-check outcomes, skipped/pending distinction, and evidence age.
5. Review approvals, change requests, unresolved threads, and required approval policy.
6. Dependency and merge-conflict status.
7. Security, compatibility, migration, data-loss, supply-chain, and operational risk prompts where relevant.
8. Missing evidence and questions requiring maintainer judgment.
9. Explicit human decision states: approve, request_changes, comment, defer, or decline.
10. A provenance manifest and packet digest.

The human is responsible for reading the diff and deciding whether the change is acceptable. ready_for_merge_review is not an approval recommendation by itself.

## Safety boundary

- Read-only by default; packet generation does not write to GitHub.
- No simulated human approval, identity impersonation, or approval-count contribution.
- No automatic submission of reviews or comments.
- No merge or auto-merge operation.
- A human decision is advisory input until separately submitted through a permitted workflow and policy gate.
- Missing, stale, contradictory, or inaccessible evidence is shown as unknown, never silently treated as safe.

## Acceptance criteria

- Exact-head binding and stale-packet detection.
- All evidence references retained in output.
- Explicit distinction between facts, inferences, and unanswered questions.
- No GitHub write scopes or provider mutation code in the engine.
- Tests cover changed-head invalidation, incomplete evidence, skipped checks, unresolved threads, and all five human decision states.

## Offline implementation

`scripts/merge_review_handoff.py human-packet --input <file>` builds the packet from an AMRVE report plus a revision-pinned PR snapshot. It recomputes and verifies the canonical AMRVE report SHA-256 before using the report, rejects a changed base/head SHA, validates nested evidence shapes, and refuses an AMRVE report that claims authorization or a performed merge. Output conforms to `schemas/human-merge-review-packet.schema.json`; the decision remains null until a human maintainer acts outside this read-only packet generator.
