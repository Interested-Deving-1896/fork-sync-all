# FSA Fork/Clone Owner Onboarding & Review-Policy Engine

## Purpose

Provide a consistent, auditable review-policy onboarding path whenever FSA creates, imports, adopts, or registers a new fork or clone. The engine records and validates the accountable human owner, repository relationship, explicit policy acceptance, and any organization delegation. These records support provenance and onboarding accountability only. **They never grant an author exemption from mandatory independent human review**, including for founders, repository owners, lead maintainers, or sole contributors. Every author must receive an eligible review from someone distinct from the author and other excluded contributors.

## Ownership and identity rules

- Bind evidence to provider, canonical host, immutable repository ID, current owner login and immutable owner/account ID, repository relationship, and source repository identity.
- A personal fork's owner is the owner reported by the provider for the new fork. Never inherit the upstream repository's owner or maintainer as the fork owner.
- A clone is not proof of provider ownership. It must be enrolled against a provider-verified repository record and source provenance before the policy can be evaluated.
- For organization-owned repositories, the organization is not a human author. A named human lead maintainer/developer requires explicit, auditable owner delegation. Organization membership or write access alone is insufficient.
- Account/repository transfers invalidate prior owner evidence and require re-verification and renewed policy acceptance. Both provider verification and acceptance are bound to the exact immutable repository ID and current owner ID.
- Organization delegation is bound to the exact organization ID, repository ID, delegated human account ID, provider evidence reference, owner approval, and active/non-revoked state. A non-empty or self-asserted delegation object is not sufficient.
- Identity matching uses both provider account ID and login. A matching login alone is insufficient.

## Decision model

The evaluator is offline and fail-closed:

- `review_required`: ownership/enrollment evidence is valid and the independent review requirement still applies to every author.
- `review_required_and_other_gates_blocked`: independent review is required and one or more CI, security, policy, or authorization gates are not clear.
- `blocked_insufficient_or_invalid_owner_evidence`: identity, ownership, acceptance, or provenance evidence is absent or inconsistent. The result remains fail-closed and still requires independent review.

The report always sets `independent_review_exempt=false`, `review_required=true`, `review_exemption_reason=null`, `merge_permitted=false`, `authorization_granted=false`, and `provider_writes_performed=false`. Ownership evidence is not self-approval, independent approval, merge permission, authorization, or a branch-protection bypass.

## Existing FSA lifecycle integration points

The repository audit identified two existing lifecycle paths:

1. `scripts/onboard-repo.sh` / `.github/workflows/onboard-repo.yml`: repository onboarding is driven by `repository_dispatch`, registered-import/template-consumer changes, or manual dispatch. The owner-policy preflight belongs after the target repository's provider metadata has been read back and before labels, branch-protection changes, welcome-issue creation, or downstream workflow dispatches.
2. `scripts/clone-org.sh` / `.github/workflows/clone-org.yml`: the clone workflow creates the destination repository under `TARGET_ORG`, then pushes cloned refs and may register ongoing imports. The owner-policy evidence must be collected from the destination repository after creation and before ref writes/ongoing-sync registration. The source owner is provenance only; the target repository's owner is authoritative.

These paths are documented as integration targets, not modified or activated by this proposal. Current workflows do not collect explicit per-repository owner policy acceptance or the required owner/delegation evidence. The evaluator rejects unbound verification/acceptance evidence, owner or repository transfers, and missing, mismatched, unverified, or revoked organization delegation. Provider adapters must independently establish the truth of evidence fields; the offline evaluator does not authenticate an evidence reference or query a provider. Automatically granting exemptions from a workflow's `OWNER`/`TARGET_ORG` input alone would be unsafe and would confuse an organization owner with a human maintainer. The first integration should therefore be a report-only preflight that blocks *exemption issuance* (not ordinary repository creation) when evidence is missing, until an explicit owner-enrollment mechanism exists.

## Fork/clone lifecycle

1. Discover a create/fork/import/clone event from the owning FSA lifecycle.
2. Read back the new repository's provider metadata and immutable identity.
3. Establish relationship and source provenance; distinguish fork from clone.
4. Verify the current repository owner and the enrolled human owner principal.
5. Obtain explicit owner acceptance of the review-policy scope.
6. Emit versioned evidence and an offline/report-only decision.
7. Reconcile owner transfers, repository renames, source changes, and revoked delegations by invalidating stale evidence and requiring re-enrollment.

No provider write, webhook installation, repository setting update, review submission, reviewer request, branch-protection change, merge, or workflow dispatch is performed by this MVP.

## Integration boundaries

- Reuse the existing FSA repository-creation/import/installation lifecycle; do not create a parallel repository registry or clone manager.
- #1011 remains the sole authorization authority.
- #1168 remains the sole engine/capability registry.
- #1175 remains the workflow-binding authority.
- #1031 remains the parent accountability and review-governance objective.
- The existing independent-review evaluator and policy engine remain the review-evidence owners; this engine supplies owner identity/enrollment evidence to them rather than duplicating review evaluation.
- Any later provider adapter or automatic enrollment requires verified provider-specific ownership evidence and a separately authorized writer boundary.

## Rollout

This engine is proposed and pending. Begin with offline fixtures and report-only evaluation. Do not enforce exemptions operationally or change repository rulesets until provider adapters, ownership-transfer handling, organization delegation, audit integration, and exact-head conformance tests are complete and accepted through the canonical registry/binding process.

## GitHub provider readback adapter (report-only)

`scripts/github_owner_provider_readback.py` is a GET-only adapter for GitHub.com. It reads the destination repository record and returns the provider-reported immutable repository ID, current owner ID/login/type, repository name, and fork flag. It uses the fixed `api.github.com` host, validates owner/name locators (including rejecting dot-segment path components), refuses HTTP redirects so an authorization header cannot be forwarded to another endpoint, supports an optional `GH_TOKEN`/`GITHUB_TOKEN` for private-repository reads, and never accepts an arbitrary API host or performs provider writes.

For a GitHub fork, the adapter additionally reads the requested source repository and requires GitHub's `fork` flag and `parent` repository ID/full name to match. For a clone, it can read the named source repository as provenance context, but GitHub does not expose a provider assertion that an arbitrary destination was cloned from that source; the adapter therefore leaves `source_relationship_verified=false`. It never upgrades a clone's source locator into proof of derivation.

The output contract is `schemas/github-owner-provider-readback.schema.json`. Its conditional schema rules enforce the relationship/source combination: standalone has no source, fork requires a source and verified parent relationship, and clone has source context but never a verified derivation claim. Unit tests cover personal and organization owner types, fork-parent matching and mismatch, clone limitations, required source locators, unsafe locator rejection, and redirect refusal. The collector's report is *not* an owner-policy evidence document: it does not establish the human owner's role, explicit acceptance, organization delegation, or acceptance freshness. It must not be used to set `verified_repository_owner`, `accepted_policy`, or `owner_approved` without a separate authenticated enrollment mechanism. No workflow invokes this collector yet.

Example (read-only):

```sh
python3 scripts/github_owner_provider_readback.py \
  --repository new-owner/project-fork \
  --relationship fork \
  --source-repository upstream/project
```

A missing token may work for public repositories; private repositories require a token with read access. The collector does not print or persist the token. Its JSON output is evidence of a readback operation only, not a signed provider attestation or permission to bypass any gate.
