# Agnostic Independent Reviewer Engine

**Status:** proposed, offline policy contract and snapshot evaluator; not registered or activated  
**Canonical owner:** Fork-Sync-All (FSA)  
**Related governance:** #1011, #1168, #1175, #1526

## Purpose

Provide provider-neutral reviewer eligibility, routing, conflict detection, and evidence aggregation for GitHub, GitLab, and future forge providers. The engine coordinates review evidence; it does not manufacture independence, cast votes for humans, or authorize merges.

## Mandatory independent review

Every contribution requires an eligible independent human review before acceptance or merge, including contributions by repository creators, founders, lead maintainers, and lead developers. Author identity, ownership, seniority, or sole-maintainer status does not create an exemption. The author is never an independent reviewer of their own contribution.

If no eligible independent reviewer is available, the disposition is blocked. A self-attestation may document that reviewer capacity is unavailable, but it is informational only and cannot satisfy independent review, a required approval, or a protected-branch rule.

## Default maintainer and reviewer routing

The initial policy names `Interested-Deving-1896` as the primary/default human maintainer contact for repositories owned by this account and the OpenOS Project OSP/OOC infrastructure and mirror chain. For work authored by someone else, route the first human review request to this account only when eligible and conflict-free. This is not an exclusive assignment or a grant of additional repository permissions.

A repository's actual CODEOWNERS, team membership, branch rules, permissions, and organization policy remain authoritative. Apply organization-wide routing only after per-repository membership and permission checks.

## Review independence

A review is independent only when the reviewer is not the PR/MR author, did not materially author/control the contribution, has no invalidating conflict, and is eligible under repository policy and permissions. Automated systems (FSA, Dependabot, CI, scanners, and Vouch) produce evidence; they are not human independent reviewers and cannot create human approval.

## Evidence wiring

Evidence must retain provider, producer, subject revision, timestamp, result, provenance, and limitations. Re-run or invalidate evidence when the head revision changes. Automated green checks do not equal human approval.

## Offline evaluator

The branch includes `scripts/agnostic_independent_reviewer.py`, a deterministic snapshot evaluator. It filters author/conflicted/unverified/ineligible reviewer candidates, prioritizes the configured maintainer for other contributors' work, counts only exact-head eligible human approvals, separates stale evidence, and always requires independent review until such approval is present. All output remains report-only; merge permission is false and no provider writes occur.

## Integration boundaries

- #1011 remains the sole authorization authority.
- #1168 remains the sole engine registry; this proposal stays pending until registration criteria are resolved.
- #1175 remains the owner of workflow bindings; no workflow is activated by this proposal.
- GitHub/GitLab adapters may read provider evidence only in this phase. No review submission, reviewer request, branch protection, CODEOWNERS, organization membership, or repository settings mutation is introduced.

## Acceptance criteria

- No author-identity, founder, maintainer, or sole-contributor exemption exists.
- The author cannot be counted as an independent reviewer.
- Absence of an eligible reviewer blocks acceptance/merge.
- Self-attestation is informational only and never satisfies independent review.
- CI, security, policy, provenance, authorization, and operational gates remain independently enforced.
- Stale evidence is rejected after a head SHA change.
- Decisions are deterministic, auditable, and report-only.
