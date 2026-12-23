# Agnostic Machine-Verifiable Architecture & CI Hardening Engine

**Identifier:** AMVACH

## Purpose

AMVACH provides a provider-neutral, evidence-backed way to describe, verify, and continuously improve repository architecture and CI enforcement. It evaluates whether architectural contracts are explicit, whether automated controls enforce them, and whether the available evidence is current and sufficient.

A green CI result is necessary in many projects, but is not proof by itself that architecture is coherent, security boundaries are enforced, or the intended tests actually ran.

## Operating principles

- **Machine-verifiable first:** represent requirements as schemas, policy manifests, assertions, test cases, and evidence records wherever practical.
- **Evidence over claims:** distinguish verified, partial, failed, and not-assessed controls. Missing evidence is never silently treated as success.
- **Provider-neutral:** model forge, CI, build, test, policy, and artifact systems through adapters; GitHub Actions is only one provider.
- **Read-only by default:** the foundation validates supplied manifests and reports; it does not change repository settings, workflows, branch protection, secrets, releases, or deployments.
- **Least privilege:** CI checks use read-only permissions unless a separately reviewed workflow has a narrowly justified need.
- **Untrusted-input aware:** pull-request code and metadata are untrusted. No privileged token, deployment credential, or write-capable context is exposed to untrusted validation jobs.
- **Human-governed changes:** proposed remediations are reviewable diffs. Independent review and FSA #1011 authorization remain mandatory.
- **Reproducible and traceable:** record tool versions, policy versions, source commit, evidence references, and timestamps where available.

## Verification domains

1. **Architecture contracts:** module boundaries, dependency direction, interfaces, ownership, layering, allowed/forbidden imports, and compatibility promises.
2. **Workflow security:** event triggers, permissions, action pinning, untrusted-code boundaries, secret exposure, reusable-workflow trust, and privileged job separation.
3. **CI completeness:** required checks, skipped/conditional jobs, test discovery, matrix coverage, timeout behavior, and failure propagation.
4. **Tests and schemas:** unit/integration/contract tests, schema dialect and validation, fixtures, negative tests, and coverage gaps.
5. **Supply-chain integrity:** dependency locks, provenance, SBOM/attestation presence, artifact identity, and trusted-publishing boundaries.
6. **Reproducibility:** pinned toolchains, deterministic build inputs, cache trust boundaries, and repeatable build/test commands.
7. **Governance:** CODEOWNERS/reviewer expectations, branch/ruleset evidence, required status checks, and separation of duties.
8. **Operational evidence:** workflow run identifiers, commit association, timestamps, artifact references, and retention/expiry.

## Lifecycle

1. **Discover** repository architecture and CI assets using read-only provider adapters.
2. **Normalize** discovered data into provider-neutral manifests.
3. **Map** architecture requirements to enforceable controls and tests.
4. **Assess** each control using explicit evidence and freshness rules.
5. **Correlate** skipped jobs, missing checks, stale evidence, policy drift, and contradictory signals.
6. **Report** findings with severity, confidence, coverage, evidence, and remediation guidance.
7. **Plan** bounded changes with file manifests, test plans, rollback notes, and authorization requirements.
8. **Propose** changes on a dedicated branch and draft PR/MR only when separately authorized and permitted.
9. **Verify** the proposed change using independent checks and reviewer assessment.
10. **Observe** drift over time without silently changing protected settings.

## Evidence semantics

Each control uses one of these states:

- `verified`: required evidence is present, valid, applicable, and current.
- `partial`: some evidence exists, but coverage or freshness is incomplete.
- `failed`: evidence demonstrates a violated requirement.
- `not_assessed`: no sufficient assessment was performed.

A missing, skipped, cancelled, stale, or unassociated check must not be represented as verified. A workflow run is evidence only for the commit and event it actually tested. Aggregate success must not conceal required jobs that failed or were skipped.

## Relationship to other FSA engines

- **AAIE:** supplies intake, provenance, adaptation, and integration plans; AMVACH verifies the resulting architecture and enforcement contracts.
- **Agnostic Supply-Chain Threat Engine:** supplies dependency, artifact, and threat findings; AMVACH checks whether required supply-chain controls are continuously enforced.
- **FSA Test Suite / schema validation:** provides executable test and schema evidence.
- **PR-event containment and reviewer engines:** enforce untrusted-input boundaries and independent review.
- **FSA Layout / FSA-as-Vendor:** provides repository layout and import contracts that AMVACH can verify.
- **GitHub and GitLab adapters:** provide read-only evidence through provider-specific collectors.
- **#1011 Global Authorization Gate:** remains authoritative for every write, dispatch, settings change, merge, mirror, release, or production action.

## Initial implementation boundary

This increment defines a machine-readable assessment contract, a standard-library-only offline validator, an example assessment manifest, tests, and a least-privilege PR/push validation workflow. It does not yet crawl repositories, inspect live branch rules, fetch workflow runs, modify CI, or certify FSA as hardened. Those require separately reviewed read-only adapters and explicit coverage reporting.

## Exit criteria for broader rollout

- Every supported architecture requirement maps to at least one executable control or is explicitly marked non-verifiable with rationale.
- Required CI checks are identified independently of whether they happened to run.
- Failed, skipped, missing, stale, and out-of-scope checks remain distinguishable.
- PR-event validation cannot access privileged credentials or write-capable tokens.
- Evidence is bound to repository, commit, event, workflow/job, tool version, and policy version.
- A second provider adapter produces equivalent normalized evidence.
- Independent review confirms the findings and any proposed remediation.
- No control is marked verified solely because a workflow's aggregate conclusion is successful.
