# KDE Frameworks Lifecycle and Migration Engine

**Status:** design contract and read-only manifest validation; no package build or deployment is enabled by this change.

## Purpose

The KDE Frameworks Lifecycle and Migration Engine is an FSA orchestration engine backed by KPort. It manages Qt and KDE source/package lifecycles as a compatibility graph, including controlled migration from Qt 5 / KDE 5 / KF5 to Qt 6 / KDE 6 / KF6.

It is a focused capability of the multi-base KDE Neon build orchestration in issue #1055, not a second build scheduler.

## Responsibility split

| Component | Owns |
|---|---|
| FSA | Origins and engine registration, upstream release discovery, policy, dry-run plans, CI orchestration, authorization, normalized evidence, provenance, deployment handoff |
| KPort | KDE project metadata, dependency graph, package recipes, Qt/KF package matrices, USE/architecture flags, native build/package backend adapters |
| kde-neon-editions | Edition/release profiles and consumption of verified package sets |
| BDFS | Artifact staging, filesystem/image verification and conversion where supported; not a competing package builder |
| KIM / Incus | Disposable VM qualification of package sets, upgrades and rollback |
| UAAPI | Provider-neutral API and evidence contracts where a shared API is needed |

KPort already has a KDE project reader, dependency resolver, Qt6/KF6 package recipes, multi-architecture package mappings, Neon channel environment scripts and a Neon Build CI workflow. The engine must consume and improve these foundations rather than duplicate them.

## Lifecycle stages

1. **Discover** upstream Qt, KDE Frameworks, Plasma and KDE Gear release metadata and source provenance.
2. **Resolve** a compatible release set for the selected channel and target tuple. Qt, KF, Plasma and Gear are a compatibility graph, not independent latest-version strings.
3. **Fetch** pinned source tags/commits; verify checksums and signatures when supplied and required by policy.
4. **Plan** dependency closure and deterministic dependency-first build order through KPort.
5. **Build / compile** in isolated, reproducible builders with bounded concurrency and retained logs.
6. **Test** upstream tests, package validation, ABI/API checks and desktop integration tests.
7. **Convert / package** outputs through KPort's target-native package backend and generate repository metadata.
8. **Migrate** downstream source and packaging with report-first analysis and reviewable patches.
9. **Stage / publish / deploy** only through authorized release and deployment adapters after all gates pass.
10. **Observe / rollback** with installed/source version tracking, security fixes, compatibility windows, regression evidence and retained rollback artifacts.

## Qt5/KDE5/KF5 to Qt6/KDE6/KF6 migration

The migration lane is distinct from routine package updates. It must:

- inventory Qt/KDE API usage, build-system declarations, compiler and language requirements;
- identify deprecated/removed APIs, changed modules, renamed packages, CMake targets, plugin metadata and runtime integration changes;
- update source and packaging in small, reviewable patches with before/after reports;
- build both the legacy and target branches when both are supported;
- validate ABI boundaries and prohibit mixing incompatible Qt major versions inside one process or package closure;
- report manual decisions and unsupported dependencies instead of guessing;
- preserve the legacy lane until downstream consumers have passed qualification.

Initial migration mode is **report-and-patch only**. It must not commit to upstream projects, merge patches automatically, replace a live desktop stack or perform unattended major-version upgrades.

## Version and channel policy

- latest-verified means the newest release that passes source, dependency, build, test and target-compatibility gates.
- Stable, beta/RC and unstable/nightly channels are isolated; unstable evidence cannot promote a stable release.
- Every build pins source refs, recipe revisions, toolchain/container image digests and dependency locks.
- A release set is promoted atomically as a compatible set; do not update one member of Qt/KF/Plasma independently if the graph says the set is incompatible.
- Target support is evidence-based per OS/base, architecture, ABI/libc, compiler and enabled Qt features. Package-name presence is not proof of buildability.

## Required manifest and evidence

The manifest in config/kde-frameworks-engine.json is intentionally plan-only. Before execution, each run must capture:

- upstream URL, immutable source ref, source digest and signature-verification result;
- Qt/KF/Plasma/Gear version set and compatibility decision;
- target OS/base, architecture, ABI/libc, compiler, toolchain and builder image digest;
- KPort recipe revision, dependency lock and deterministic build order;
- test logs/results, SBOM, package metadata and artifact hashes;
- migration findings, patch set and human-review status;
- authorization decision and publication/deployment receipt, if those stages are ever enabled.

## Authorization and fail-closed rules

Default operation is read-only discovery and dry-run planning. No upstream writes, automatic source merges, package publication, signing-key access, mirror propagation, production deployment or destructive upgrade is implied by engine registration.

Execution must use FSA's existing Origins architecture, Forge-Neutral Automation Bridge, Global Authorization Gate and evidence-normalization path. Do not introduce a parallel forge adapter or authorization bypass. Missing provenance, unresolved dependencies, unsupported targets, failed tests or incomplete evidence block promotion.

## Implementation sequence

1. Validate manifest and release-set contracts (this change).
2. Implement read-only upstream release discovery and compatibility resolution.
3. Add KPort adapter contract for fetch, resolve, build, test, package, convert and staged publication.
4. Add deterministic dependency-plan tests and representative KF6 package CI.
5. Add migration report/patch generation with fixtures for Qt5/KF5 to Qt6/KF6.
6. Add disposable KIM/Incus qualification and rollback evidence.
7. Enable publication/deployment only after separate authorization and signing/release gates are proven.

## Current limits

This initial slice does not fetch upstream sources, build packages, convert binaries, migrate source trees or deploy releases. It establishes the manifest contract and safe planning boundary; KPort CI remains the actual build environment until the FSA adapter is implemented and qualified.
