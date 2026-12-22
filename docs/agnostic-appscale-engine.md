# Agnostic AppScale Engine — FSA coordination

## Scope

Coordinate source provenance, reviewed integration and portable application
platform contracts for the BDFS Agnostic AppScale Engine. The BDFS companion
PR contains an initial offline manifest validator, JSON Schema, deterministic
plan generator, fixture-backed tests and secretless pull-request CI. This is
not an enabled deployment or authorization to execute upstream code.

## Source of record

- Primary upstream: https://github.com/AppScale/gts
- Pinned assessment commit: `46f909cf5dc5ba81faf9d81dc9af598dcf8a82a9`
  (2020-05-26).
- Upstream version/release: AppScale GTS 3.8.1, October 2019.
- Upstream README states commercial support ended in 2019; source remains
  available. Treat it as a legacy platform requiring compatibility assessment.
- Upstream root LICENSE is Apache-2.0; component and bundled dependency review
  remains mandatory.
- The supplied https://github.com/Interested-Deving-1896/eager-appscale fork is
  a separate legacy reference. Its README describes 1.13.0 (December 2013) and
  its root LICENSE states Apache-2.0. Do not confuse this snapshot with GTS 3.8.1.

## Division of responsibility

- BDFS owns application manifests, environment profiles, artifact planning and
  offline application-platform adapters.
- FSA coordinates source provenance, reviewed changes and integration tracking;
  it does not become a second application runtime.
- Preserve upstream attribution and license notices; pin source revisions and
  inventory components/dependencies before proposing any import.
- Capability requests remain unverified until evidence and a reviewed matrix
  exist. No feature is silently translated into an AppScale-specific behavior.

## Milestones

1. [x] Create the FSA coordination entry and document the BDFS/FSA boundary.
2. [x] Identify AppScale GTS as the primary upstream and pin its assessment commit.
3. [x] Record release, support-status caveat and upstream root license.
4. [x] Define the initial BDFS offline manifest/plan implementation.
5. [ ] Complete per-component/dependency license inventory and runtime/API matrix.
6. [ ] Submit implementation and tests for independent review.
7. [ ] Seek separate approval for any isolated runtime prototype or deployment.

## Boundaries

No automatic deployment, cloud provisioning, live changes, credential handling,
mirror propagation or upstream execution is authorized by this proposal.
No merge is requested. Follow existing authorization and independent review
gates. FSA may coordinate and validate metadata; BDFS remains the engine owner.
