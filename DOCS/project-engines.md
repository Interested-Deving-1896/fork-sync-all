# Project Engines

FSA's Project Engines are domain-specific profiles coordinated by the existing
Fleet Engine. They are not eight unrelated automation stacks and they do not
replace the existing build, test, security, CI, release-readiness, verification,
or provider-adapter engines.

## Initial delivery state

`config/project-engines.json` declares eight project-engine profiles and
`schema/project-engines.schema.json` defines their contract. This first
delivery is **registry-contract / audit-only**. It does not claim that the
engines are executable or that any repository has passed a build, test,
security, or release assessment.

The initial scope is based on the target repositories' available README
content and their declared upstream relationships. Where a README is only a
template, or could not be retrieved, the profile explicitly records unknowns
instead of guessing languages, frameworks, commands, or runtime requirements.

## Engine portfolio

| Project | Dedicated engine | Domain focus |
|---|---|---|
| OpenCiviWiki | Civic Engagement Project Engine | Web architecture, community contributions, privacy/data governance, content moderation, accessibility |
| wikitolearn-chapters-backend | WikiToLearn Chapters Backend Engine | Chapter domain model, API contracts, content integrity, backend dependencies |
| wikitolearn-pages-backend | WikiToLearn Pages Backend Engine | Page domain model, API contracts, rendering/content integrity, backend dependencies |
| OpenSpace | Scientific Visualization Engine | Cross-platform graphics builds, scientific data provenance, rendering performance, high-resolution displays |
| contribute-foss | FOSS Community Resource Engine | Resource/link integrity, taxonomy, contribution pathways, accessibility and licensing |
| incus-gentoo-github-pullrequest-tester | Incus/Gentoo PR Test Engine | Incus integration, Gentoo ebuild/overlay validation, isolated PR fixtures and safe test execution |
| wikitolearn-coursessecurity-backend | WikiToLearn Course Security Engine | Course authorization, access-control matrices, threat modeling and security regression plans |
| Panfrost.driver | Panfrost GPU Driver Engine | Kernel/driver source, GPU generations, Mesa/kernel interfaces, firmware, device trees and hardware regression |

## Execution model

Each engine follows the same lifecycle:

1. **Resolve identity and provenance** — confirm target repository, default
   branch, upstream, fork status, and ownership boundaries.
2. **Discover** — inspect source layout, manifests, dependencies, build systems,
   CI workflows, tests, licenses, documentation, and declared supported
   platforms.
3. **Assess** — apply the project's specialized checks alongside shared FSA
   checks; distinguish observed facts from inferred or missing information.
4. **Plan** — produce a deterministic, reviewable build/test/security/CI plan.
   Unknown commands and privileged requirements remain blocked.
5. **Execute only when authorized** — use existing FSA domain engines and
   provider adapters; do not duplicate their implementations.
6. **Verify** — record actual workflow results, commits, artifacts and
   operation-specific postconditions. A successful dispatch is not proof of
   successful completion.

## Safety and authority

The registry defaults to no operation authority. Registration does not grant
permission to write repositories, change settings, dispatch workflows, access
secrets, publish releases, deploy services, or run destructive operations.
Unknown build/test commands are not executed. Network access and privileged
test environments require explicit policy and approval.

The eight repositories are project targets, not automatically members of the
FSA mirror chain. Upstream relationships are provenance, not permission to
overwrite branches or tags. Keep import synchronization, template
propagation, and project-specific execution as separate decisions.

## Next implementation phases

- **Phase 0 — registry contract:** schema, project profiles and fail-closed
  defaults (this PR).
- **Phase 1 — read-only discovery:** implement inventory adapters and collect
  repository manifests, languages, workflows, tests, licenses and provenance.
- **Phase 2 — project-specific plans:** generate evidence-backed build/test
  matrices and specialized check plans for each project.
- **Phase 3 — controlled execution:** connect to existing FSA build, test,
  security, CI, verification and release-readiness engines behind explicit
  per-operation approvals.
- **Phase 4 — continuous operations:** drift detection, health reporting and
  verified lifecycle management.

The project engines should be considered operational only after their
discovery, plan, execution and verification paths are implemented and tested.
