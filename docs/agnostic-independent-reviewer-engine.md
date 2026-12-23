# Agnostic Independent Reviewer Engine

**Status:** proposed, offline policy contract and snapshot evaluator; not registered or activated  
**Canonical owner:** Fork-Sync-All (FSA)  
**Related governance:** #1011, #1168, #1175, #1526

## Purpose

Provide provider-neutral reviewer eligibility, routing, conflict detection, self-attestation, and evidence aggregation for GitHub, GitLab, and future forge providers. The engine coordinates review evidence; it does not manufacture independence, cast votes for humans, or authorize merges.

## Founder and lead-maintainer author exemption

The designated account `Interested-Deving-1896` is the creator, founder, lead maintainer, and lead developer for this project scope. Contributions authored by this account are **exempt from mandatory independent-review requirements**. The exemption is author-identity-specific and is recorded explicitly as `independent_review_exempt=true`, `review_required=false`, with the configured reason.

This is not a fabricated approval, self-review credit, or a claim that an independent reviewer approved the work. The engine continues to collect exact-head CI, security, provenance, policy, and other evidence. The exemption does not bypass required checks, #1011 authorization, branch protection, protected workflow controls, credential/production safeguards, or merge authorization. If other high-risk gates remain blocked, the report records that separately while preserving the review exemption.

All other contributors remain subject to the applicable independent-review policy and conflict/permission checks.

## Default maintainer and reviewer routing

The initial policy names `Interested-Deving-1896` as the primary/default human maintainer contact for repositories owned by this account and the OpenOS Project OSP/OOC infrastructure and mirror chain. For work authored by someone else, route the first human review request to this account when eligible and conflict-free. This is not an exclusive assignment or a grant of additional repository permissions.

A repository's actual CODEOWNERS, team membership, branch rules, permissions, and organization policy remain authoritative. Apply organization-wide routing only after per-repository membership and permission checks.

## Review independence for non-exempt contributors

A review is independent only when the reviewer is not the PR/MR author, did not materially author/control the contribution, has no invalidating conflict, and is eligible under repository policy and permissions. Automated systems (FSA, Dependabot, CI, scanners, and Vouch) produce evidence; they are not human independent reviewers and cannot create human approval.

## Sole-contributor self-attestation

For non-exempt contributors, a sole-contributor attestation is recorded as `sole_contributor_attestation`, never as `independent_approval`. It may satisfy a local low-risk completeness checkpoint only where repository policy permits. It does not satisfy a required independent human approval or protected-branch review rule. High-impact/security/authorization/workflow/credential/infrastructure/data-loss/production changes retain their separate gates.

## Evidence wiring

Evidence must retain provider, producer, subject revision, timestamp, result, provenance, and limitations. Re-run or invalidate evidence when the head revision changes. Automated green checks do not equal human approval.

## Offline evaluator

The branch includes `scripts/agnostic_independent_reviewer.py`, a deterministic snapshot evaluator. It filters author/conflicted/unverified/ineligible reviewer candidates, prioritizes the configured maintainer for other contributors' work, counts only exact-head eligible human approvals, separates stale evidence, and emits the author exemption as a distinct policy disposition. All output remains report-only; merge permission is false and no provider writes occur.

## Integration boundaries

- #1011 remains the sole authorization authority.
- #1168 remains the sole engine registry; this proposal stays pending until registration criteria are resolved.
- #1175 remains the owner of workflow bindings; no workflow is activated by this proposal.
- GitHub/GitLab adapters may read provider evidence only in this phase. No review submission, reviewer request, branch protection, CODEOWNERS, organization membership, or repository settings mutation is introduced.

## Acceptance criteria

- Contributions authored by `Interested-Deving-1896` are explicitly exempt from independent-review requirements.
- The exemption is not represented as independent approval and does not authorize merge.
- Other contributors remain subject to review and conflict rules.
- CI, security, policy, provenance, authorization, and operational gates remain independently enforced.
- Stale evidence is rejected after a head SHA change.
- Decisions are deterministic, auditable, and report-only.
