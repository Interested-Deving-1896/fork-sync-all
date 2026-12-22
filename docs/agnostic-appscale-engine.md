# Agnostic AppScale Engine — FSA coordination

## Scope

Coordinate source provenance, reviewed integration and portable application
platform contracts for the BDFS Agnostic AppScale Engine. This is a design
proposal, not an enabled deployment or an authorization to execute upstream code.

Sources: https://github.com/AppScale and
https://github.com/Interested-Deving-1896/eager-appscale (master).
The latter README describes AppScale 1.13.0, dated December 2013; assess
current upstream, licensing, dependencies and compatibility before reuse.

## Division of responsibility

- BDFS owns application manifests, environment profiles, artifact planning and
  offline application-platform adapters.
- FSA coordinates source provenance, reviewed changes and integration tracking;
  it does not become a second application runtime.
- Preserve upstream attribution and license notices; inventory components
  and pin source revisions before proposing any import.

## Milestones

1. Record upstream inventory and license review.
2. Agree on versioned manifest and capability report with BDFS.
3. Validate deterministic offline plans using fixtures, including unsupported
   capabilities and missing inputs.
4. Submit implementation and tests for independent review.
5. Seek separate approval for any isolated runtime prototype or deployment.

## Boundaries

No automatic deployment, cloud provisioning, live changes, credential handling,
mirror propagation or upstream execution is authorized by this proposal.
No merge is requested. Follow existing authorization and independent review gates.
