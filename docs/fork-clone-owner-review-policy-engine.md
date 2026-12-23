# FSA Fork/Clone Owner Onboarding & Review-Policy Engine

## Purpose

Provide a consistent, auditable review-policy onboarding path whenever FSA
creates, imports, adopts, or registers a new fork or clone. The accountable
human owner of each newly established repository may receive the same
author-identity-specific exemption from mandatory independent review that is
defined for `Interested-Deving-1896`.

The exemption is deliberately narrower than repository ownership: it applies
only to contributions authored by the verified, enrolled human owner identity.
It does not exempt other contributors, co-authors, bots, agents, or delegated
identities merely because they have write access.

## Ownership and identity rules

- Bind evidence to provider, canonical host, immutable repository ID, current
  owner login and immutable owner/account ID, repository relationship, and
  source repository identity.
- A personal fork's owner is the owner reported by the provider for the new
  fork. Never inherit the upstream repository's owner or maintainer as the
  fork owner.
- A clone is not proof of provider ownership. It must be enrolled against a
  provider-verified repository record and source provenance before the policy
  can be evaluated.
- For organization-owned repositories, the organization is not a human author.
  A named human lead maintainer/developer requires explicit, auditable owner
  delegation. Organization membership or write access alone is insufficient.
- Account/repository transfers invalidate prior owner evidence and require
  re-verification and renewed policy acceptance.
- Identity matching uses both provider account ID and login. A matching login
  alone is insufficient.

## Decision model

The evaluator is offline and fail-closed:

- `owner_exempt_review_not_required`: verified enrolled owner authored the
  contribution and the separately supplied CI, security, policy, and
  authorization gates are all clear.
- `owner_exempt_but_other_gates_blocked`: owner exemption applies, but one or
  more independent gates are not clear.
- `review_required`: author is not the enrolled owner.
- `blocked_insufficient_or_invalid_owner_evidence`: identity, ownership,
  acceptance, or provenance evidence is absent or inconsistent.

The report always sets `merge_permitted=false`,
`authorization_granted=false`, and `provider_writes_performed=false`.
The review exemption is not self-approval, independent approval, merge
permission, authorization, or a branch-protection bypass.

## Fork/clone lifecycle

1. Discover a create/fork/import/clone event from the owning FSA lifecycle.
2. Read back the new repository's provider metadata and immutable identity.
3. Establish relationship and source provenance; distinguish fork from clone.
4. Verify the current repository owner and the enrolled human owner principal.
5. Obtain explicit owner acceptance of the review-policy scope.
6. Emit versioned evidence and an offline/report-only decision.
7. Reconcile owner transfers, repository renames, source changes, and revoked
   delegations by invalidating stale evidence and requiring re-enrollment.

No provider write, webhook installation, repository setting update, review
submission, reviewer request, branch-protection change, merge, or workflow
dispatch is performed by this MVP.

## Integration boundaries

- Reuse the existing FSA repository-creation/import/installation lifecycle; do
  not create a parallel repository registry or clone manager.
- #1011 remains the sole authorization authority.
- #1168 remains the sole engine/capability registry.
- #1175 remains the workflow-binding authority.
- #1031 remains the parent accountability and review-governance objective.
- The existing independent-review evaluator and policy engine remain the
  review-evidence owners; this engine supplies owner identity/enrollment
  evidence to them rather than duplicating review evaluation.
- Any later provider adapter or automatic enrollment requires verified
  provider-specific ownership evidence and a separately authorized writer
  boundary.

## Rollout

This engine is proposed and pending. Begin with offline fixtures and
report-only evaluation. Do not enforce exemptions operationally or change
repository rulesets until provider adapters, ownership-transfer handling,
organization delegation, audit integration, and exact-head conformance tests
are complete and accepted through the canonical registry/binding process.
