# Agnostic Independent Reviewer Engine

**Status:** proposed, offline policy contract and snapshot evaluator; not registered or activated  
**Canonical owner:** Fork-Sync-All (FSA)  
**Related governance:** #1011, #1168, #1175, #1526

## Purpose

Provide provider-neutral reviewer eligibility, routing, conflict detection, self-attestation, and evidence aggregation for GitHub, GitLab, and future forge providers. The engine coordinates review evidence; it does not manufacture independence, cast votes for humans, or authorize merges.

## Default maintainer and reviewer routing

The initial policy names `Interested-Deving-1896` as the primary/default human maintainer contact for:

- repositories owned by `Interested-Deving-1896`;
- the OpenOS Project OSP infrastructure core; and
- the OpenOS Project Ecosystem OOC infrastructure core and mirror chain.

For work authored by someone else, route the first human review request to `Interested-Deving-1896` when the account is an eligible collaborator and has no conflict. The same account is the default triage/contact owner for in-scope work, but this is not an exclusive assignment or a grant of additional repository permissions.

If `Interested-Deving-1896` authored or materially controlled the contribution, do not request or count that account as an independent reviewer. Route to another eligible reviewer. If no such reviewer exists, use the sole-contributor attestation path below; do not label it independent approval.

A repository's actual CODEOWNERS, team membership, branch rules, permissions, and organization policy remain authoritative. This policy does not assert that the default maintainer is currently a member or CODEOWNER in every OSP/OOC repository. Apply organization-wide routing only after per-repository membership and permission checks.

## Review independence

A review is independent only when the reviewer:
- is not the PR/MR author;
- did not materially author, control, or approve the same contribution on the author's behalf;
- is not using an alternate identity controlled by the author;
- has no declared or detected conflict that invalidates the review; and
- is eligible under the repository's policy and permissions.

Automated systems, including FSA, Dependabot, CI, scanners, and vouch checks, produce evidence. They are not human independent reviewers and cannot create a human approval.

## Sole-contributor self-attestation

Any contributor may submit a self-review when they are the sole contributor for the affected component or change. Record it as `sole_contributor_attestation`, never as `independent_approval`.

Required evidence:
1. author identity and exact repository, PR/MR, base/head immutable revisions;
2. affected component and why no other contributor/reviewer is available;
3. checklist of tests, security checks, dependency checks, provenance, and known limitations;
4. unresolved risks and rollback/recovery notes where applicable;
5. timestamp and explicit declaration that the attestation is self-authored;
6. an expiry/re-review trigger when another qualified contributor becomes available.

The attestation may satisfy a local documentation/completeness checkpoint for low-risk, reversible, non-privileged changes when repository policy explicitly permits it. It does **not** satisfy a required independent human approval, required CODEOWNER approval, or protected-branch review rule. It must not enable merge, deployment, release, credential changes, privileged workflow activation, mirror propagation, or production mutation by itself.

High-impact, security-sensitive, authorization, workflow, credential, infrastructure-control, data-loss, and production changes remain blocked pending genuinely independent review and any additional required authorization. A no-reviewer condition is a recorded blocker, not approval.

## Vouch and evidence wiring

Vouch is an identity/trust and contributor-history input, not a review vote:
- vouched/verified status may help establish identity and reviewer eligibility;
- denounced, suspended, or unverified identities are handled by the vouch policy and may be excluded or escalated;
- a vouch never substitutes for a review or approval;
- a vouch tier must not override author/reviewer conflict checks.

Aggregate independent evidence from:
- FSA policy and source-review engines;
- CI and deterministic contract/test results;
- Dependabot or equivalent dependency alerts and update metadata;
- code scanning, secret scanning, license/provenance and supply-chain checks;
- CODEOWNERS and repository/team permissions;
- human review submissions and resolved review threads;
- PR/MR lifecycle, exact revisions, and stale-review detection.

Each evidence item must retain provider, producer, subject revision, timestamp, result, provenance, and limitations. Re-run or invalidate evidence when the head revision changes. Automated green checks do not equal human approval.

## Routing sequence

1. Normalize repository, PR/MR, author, source/base refs, and immutable SHAs.
2. Load the repository policy, CODEOWNERS, permission state, vouch/identity evidence, and conflict declarations.
3. Exclude the author and conflicted identities from independent reviewer candidates.
4. Prefer the configured primary human reviewer if eligible; otherwise route to eligible CODEOWNERS/team reviewers and then the approved reviewer pool.
5. If no independent reviewer is available, request a sole-contributor attestation and report the exact residual gate. Do not silently waive required independent approval.
6. Aggregate automated and human evidence against the exact head SHA.
7. Emit a report-only readiness decision. Merge and all other mutations remain with their existing owners and #1011 authorization.

## Offline evaluator

The branch includes `scripts/agnostic_independent_reviewer.py`, a deterministic
snapshot evaluator. It accepts a JSON PR/MR snapshot and emits a JSON report.
Example:

```sh
python scripts/agnostic_independent_reviewer.py /path/to/review-snapshot.json
pytest -q tests/test_reviewer_policy.py tests/test_agnostic_independent_reviewer.py
```

The evaluator filters the author, conflicted identities, unverified permissions,
and ineligible candidates; prioritizes the configured maintainer only when
eligible; counts only exact-head, permission-verified, non-conflicted human
`APPROVED` reviews; separates stale evidence; and labels sole-contributor
attestation distinctly. An attestation is considered only when no eligible
independent reviewer is present, and never clears a blocked risk class.
All output is explicitly report-only with merge permission false and no
provider writes. It consumes a supplied snapshot; it does not yet fetch GitHub,
GitLab, CODEOWNERS, Vouch, Dependabot, or scanner data itself.

## Integration boundaries

- #1011 remains the sole authorization authority.
- #1168 remains the sole engine registry; this proposal stays pending until its canonical manifest and registration criteria are resolved.
- #1175 remains the owner of workflow bindings; no workflow is activated by this proposal.
- #1526's ordinary PR and privileged PR-target containment boundaries remain distinct and authoritative.
- Vouch remains responsible for contributor trust state; it does not assign approval.
- GitHub/GitLab adapters may read provider evidence only in this phase. No provider write, review submission, reviewer request, branch protection, CODEOWNERS, organization membership, or repository settings change is introduced here.

## Acceptance criteria

- A contributor cannot independently approve their own work through this engine.
- Sole-contributor attestations are visibly distinct and cannot satisfy independent-review branch protection.
- The default maintainer is selected only when eligible and non-conflicted.
- Vouch and automated checks never become human approval.
- Stale evidence is rejected after a head SHA change.
- Missing membership, permission, CODEOWNERS, or identity evidence fails closed for routing claims.
- Decisions are deterministic, auditable, and report-only.
- No merge, dispatch, deployment, release, mirror, credential, or production writer is added.

## Current operational limitation

The connected GitHub integration can inspect and change the canonical FSA repository, but organization-wide OSP/OOC collaborator membership and CODEOWNERS could not be verified through the available integration. Therefore this proposal defines the intended default routing policy but does not claim that it has been applied to every OSP/OOC repository.
