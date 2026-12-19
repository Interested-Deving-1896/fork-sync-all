# Agnostic Programming Language Migration & Update Engine

## Purpose

Continuously inventory language runtimes, compiler toolchains, language-level constraints, and CI/build pins across four FSA populations:

1. Canonical FSA repository.
2. FSA mirror chain (GitHub and GitLab destinations).
3. FSA template repositories and their consumers.
4. FSA-managed repositories, including registered imports where policy permits.

The engine detects drift from supported stable releases, identifies end-of-life/security-support concerns, and prepares evidence-backed, reviewable migration proposals. It does not equate "latest available" with "safe to deploy".

## Architecture

- **Discovery:** inspect repository trees and recognized version/manifest files; distinguish runtime pins, minimum supported versions, compatibility ranges, and dependency/tool versions.
- **Release intelligence:** ingest release and support-window metadata from authoritative upstream sources, retaining source URL, retrieval time, channel, and provenance. Cache snapshots and pin their schema/data version.
- **Policy evaluation:** default to latest stable *supported* release; honor project-specific pins, platform constraints, LTS policies, and explicit prerelease opt-ins.
- **Compatibility analysis:** classify patch/minor/major changes; inspect breaking-change notes, dependency constraints, build images, CI matrices, architecture/OS support, and downstream template consumers.
- **Migration planning:** produce a deterministic report and, only after gates pass, a dedicated branch and draft PR with focused changes, tests, changelog, rollback notes, and affected repository inventory.
- **Verification:** run existing project test suites and relevant language-version matrices; record skipped/unavailable checks rather than treating them as success.
- **Propagation:** after separately approved merge and propagation, reconcile mirror/template/managed repositories against the canonical approved migration. Never independently drift mirrors.

## Version policy

- Stable releases are the default. Nightly, preview, beta, RC, and other prereleases require explicit per-repository opt-in.
- Prefer supported stable versions; report end-of-life versions and security support separately.
- Preserve declared minimum supported versions and compatibility ranges unless maintainers explicitly approve narrowing them.
- Keep reproducible toolchain pins where appropriate; update CI matrices and container images consistently.
- A major release requires breaking-change review and downstream compatibility testing. It is never an unattended bulk rewrite.
- Multiple supported versions may be intentional. The engine must not collapse a compatibility matrix to one version.
- Language runtimes, compilers, package managers, linters, build tools, and action/container runtimes are separate inventory dimensions.

## Initial implementation boundary

The included Python utility is a dependency-free, read-only local inventory prototype. It recognizes selected version/manifests for Python, JavaScript/TypeScript, Java, Go, Rust, .NET, Ruby, PHP, and shell-related configuration. It emits advisory classifications only when a caller supplies a separately verified release-data snapshot. It does not fetch release data, execute project code, edit repositories, or open PRs.

The prototype's manifest extraction is intentionally conservative and incomplete. It treats Go's `go` directive as a minimum language-version declaration rather than an exact compiler pin; such constraints are routed to manual review. Constraints such as `>=3.10`, toolchain ranges, version aliases, generated files, monorepos, and nested workspace policies require richer ecosystem-specific parsers before automated migration.

## Required gates

1. Repository enrollment, ownership, branch, and population are verified.
2. Language/runtime declaration is supported by source evidence.
3. Release data is authoritative, fresh, and provenance-recorded.
4. Target channel and support status satisfy repository policy.
5. Compatibility and breaking changes are reviewed.
6. Dependencies, build images, CI workflows, and template consumers are assessed.
7. Tests/builds pass on the intended matrix, or exceptions are explicitly documented.
8. A human reviews the proposed diff and rollback plan.

## Security and authorization boundaries

Read-only inventory is the default. No credentials are required for public repository analysis. Private repositories must be accessed only through already-authorized FSA connections and least-privilege scopes. Do not expose secrets in reports.

This PR does not enable schedules, dispatch workflows, change repository settings, write to mirrors, modify managed repositories, install applications, rotate credentials, merge PRs, release artifacts, or deploy. Those actions remain separately authorized under FSA #1011. All migrations are proposed on dedicated branches and draft PRs until review and approval.

## Next phases

1. Add authoritative release/support data adapters with freshness and provenance checks.
2. Expand ecosystem-specific parsers and repository-tree discovery.
3. Register canonical, mirror, template, and managed-repository populations through the existing FSA enrollment/authorization model.
4. Add deterministic migration plans and dry-run impact graphs.
5. Add opt-in scheduled read-only scans and PR creation after workflow/authorization review.
6. Add approved merge and mirror propagation as separately gated lifecycle stages.
