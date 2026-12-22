# Agnostic AppScale Engine — FSA coordination

## Scope

Coordinate source provenance, reviewed integration and portable application
platform contracts for the BDFS Agnostic AppScale Engine. The BDFS companion
PR now contains an initial offline manifest validator, JSON Schema, deterministic
plan generator, fixture-backed tests and secretless pull-request CI. This is not
an enabled deployment or authorization to execute upstream code.

Sources:
- https://github.com/AppScale
- https://github.com/Interested-Deving-1896/eager-appscale (default branch: master)

The supplied repository README describes AppScale 1.13.0, dated December 2013,
and historically lists Python, Java, PHP and Go. Do not interpret that as a
current support guarantee. Exact source revisions, licenses, dependencies and
compatibility still require verification.

## Division of responsibility

- BDFS owns application manifests, environment profiles, artifact planning and
  offline application-platform adapters.
- FSA coordinates source provenance, reviewed changes and integration tracking;
  it does not become a second application runtime.
- Preserve upstream attribution and license notices; inventory components and
  pin exact source revisions before proposing any import.
- Capability requests remain unverified until evidence and a reviewed matrix
  exist. No feature is silently translated into an AppScale-specific behavior.

## Milestones

1. [x] Create the FSA coordination entry and document the BDFS/FSA boundary.
2. [x] Record the upstream source URLs and legacy-status caveat.
3. [x] Define the initial BDFS offline manifest/plan implementation.
4. [ ] Record exact upstream revisions, component inventory and license review.
5. [ ] Agree on verified runtime/capability matrix and compatibility evidence.
6. [ ] Submit implementation and tests for independent review.
7. [ ] Seek separate approval for any isolated runtime prototype or deployment.

## Boundaries

No automatic deployment, cloud provisioning, live changes, credential handling,
mirror propagation or upstream execution is authorized by this proposal.
No merge is requested. Follow existing authorization and independent review
gates. FSA may coordinate and validate metadata; BDFS remains the engine owner.
