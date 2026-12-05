# Version Pinning Engines — architecture and implementation contract

Status: initial GitHub Actions adapter implemented in PR #1351; this document remains the broader implementation contract. It does not claim cross-ecosystem enforcement is complete or that any repository-wide pins have been approved.

## Purpose

FSA should provide two distinct engines that work together:

- **Pinned Version Engine (PVE):** establishes and maintains the intended versions. It resolves approved version selections into immutable source and artifact identities, writes or updates pin records, and manages authorized pin changes.
- **Version Pinned Engine (VPE):** enforces and verifies those records. It checks that dependency resolution, source checkout, build inputs, generated artifacts, release assets and deployment inputs match the approved pins, and emits drift findings and evidence.

The Pinned Version Engine is the policy-controlled authoring side; the Version Pinned Engine is the verification/enforcement side. They must share one version-pin data contract. Do not implement two competing pin stores or duplicate dependency managers.

## FSA ownership and boundaries

FSA owns the canonical pin record, source admission, immutable revision resolution, authorization, policy evaluation, workflow orchestration, provenance and audit evidence.

Other systems remain responsible for their existing domains:

- BDFS reports target/runtime/OS/architecture capability and qualification evidence. It must not independently rewrite FSA's canonical pins.
- KPort resolves provider-specific package/runtime availability and target-native delivery constraints. It must not silently substitute a different version.
- Existing package managers, language-native lockfiles, source-control clients and build systems remain execution adapters. These engines coordinate and verify them; they do not replace them.

## Engine A — Pinned Version Engine

Responsibilities:

1. Accept a requested dependency/source/runtime/toolchain identity and version constraint.
2. Resolve the request against an approved source/registry and policy.
3. Record immutable identities wherever available: Git commit, tag object plus peeled commit, package digest, OCI image digest, artifact checksum, or equivalent.
4. Record the human-readable version separately from the immutable identity. A version label alone is not an immutable pin.
5. Generate or update supported lockfiles/manifests through the relevant adapter without discarding unrelated user changes.
6. Require an authorized change request for pin updates, including actor, reason, old value, new value, policy evaluation and timestamp.
7. Support explicit pin scopes: repository, workspace, component, build profile and target profile. Define deterministic precedence and reject ambiguous conflicting pins.
8. Support update policies such as manually managed, scheduled proposal, security-only proposal, and bounded update windows. Updates create reviewable changes; they do not silently mutate protected pins.
9. Preserve previous pin revisions and produce a signed or otherwise tamper-evident change record where signing infrastructure is configured.

It must not choose a newer version merely because it exists, infer trust from a mutable tag, or treat a version range as an exact pin.

## Engine B — Version Pinned Engine

Responsibilities:

1. Load and validate the canonical pin set and its schema/version.
2. Verify fetched source revisions, package checksums, image digests, toolchain versions and lockfile contents against the pins before use.
3. Verify that build and release workflows consume the pinned values rather than floating tags, unbounded ranges or unverified latest aliases.
4. Detect pin drift, missing pins, conflicting scopes, stale lockfiles, unpinned transitive dependencies and mutable-source references.
5. Enforce configurable modes:
   - `audit`: report discrepancies without blocking;
   - `warn`: report and annotate, with configured continuation;
   - `strict`: fail the affected protected build/release/deployment gate on mismatch or missing required evidence.
6. Produce machine-readable findings with expected value, observed value, source, workflow/job, severity, policy, remediation hint and evidence references.
7. Verify that generated artifacts correspond to the pinned inputs by recording artifact digests and build provenance. A matching version string alone is insufficient.
8. Re-check pins at trust boundaries: source admission, dependency resolution, build start, artifact promotion, release publication and deployment handoff.
9. Never auto-correct a mismatch by silently changing the canonical pin. Route proposed changes back through the Pinned Version Engine and its authorization process.

Strict mode should fail closed for protected release and deployment paths when required identity or integrity evidence is unavailable. Audit mode must remain explicitly non-enforcing and must never be described as a successful pin verification.

## Shared version-pin record

The canonical record should be format-versioned and machine-readable. The following is an illustrative contract, not a finalized schema:

```json
{
  "schema_version": "1",
  "pins": [
    {
      "id": "example.library",
      "kind": "package",
      "ecosystem": "maven",
      "name": "org.example:library",
      "version": "2.4.1",
      "source": {
        "registry": "approved-registry",
        "immutable_revision": null
      },
      "integrity": {
        "algorithm": "sha256",
        "digest": "REPLACE_WITH_VERIFIED_DIGEST"
      },
      "scope": {
        "repository": "owner/repository",
        "component": "example-component"
      },
      "policy": {
        "update_mode": "manual",
        "enforcement": "strict"
      },
      "evidence": {
        "admission_record": "evidence-reference",
        "approved_change": "change-reference"
      }
    }
  ]
}
```

The example digest and evidence references are placeholders and must not be treated as real values. Ecosystem-specific adapters may add fields, but must preserve the common identity, scope, policy and evidence semantics.

Minimum record requirements:

- stable pin ID and ecosystem/type;
- canonical package/source identity and human-readable version;
- immutable revision and/or cryptographic digest when the ecosystem supports it;
- source/registry identity and trust/admission status;
- scope and deterministic precedence;
- enforcement/update policy;
- provenance and authorization/evidence references;
- schema version and change history.

Do not fabricate digests for ecosystems that do not expose them. Such pins must be marked with the weaker identity class and policy must decide whether that is acceptable. For protected release paths, missing required integrity data is a gate failure.

## Lifecycle and workflow

1. **Request:** a user or approved automation proposes a dependency, source, toolchain or runtime version.
2. **Resolve:** Pinned Version Engine resolves candidate metadata from an approved source.
3. **Admit:** FSA source-admission policy checks provenance, license/security status and allowed origin.
4. **Pin:** an authorized change records immutable identities and updates relevant lockfiles/manifests.
5. **Review:** normal branch protection and review gates apply; protected pins are never silently changed.
6. **Verify:** Version Pinned Engine checks the resolved inputs and workflow configuration before execution.
7. **Build:** adapters execute using the verified inputs and emit provenance/SBOM/artifact digests.
8. **Promote:** Version Pinned Engine re-verifies the artifact-to-input evidence; FSA release policy authorizes promotion.
9. **Drift response:** findings are classified and routed to a reviewable pin update or remediation; the verifier does not mutate the baseline.

## Required adapters and coverage

Implement adapters incrementally, each with fixtures and conformance tests. Candidate ecosystems include Git sources/submodules, GitHub Actions and reusable workflows, container/OCI images, Go modules, Rust/Cargo, Java/Maven/Gradle, Bazel, Python, Node.js, Debian packages and other package ecosystems already supported by FSA.

Do not claim universal support based on a generic parser. Each adapter must declare supported identity types, lockfile formats, transitive dependency coverage, digest availability, limitations and test evidence. GitHub Actions references should prefer immutable commit SHAs over mutable branch/tag references. OCI references should prefer manifest digests. Language package adapters must verify lockfiles and registry integrity metadata where available.

## Security and failure handling

- Treat pin files, lockfiles, workflow YAML and registry metadata as untrusted input.
- Reject malformed schemas, duplicate IDs, ambiguous scope precedence and unsupported schema versions.
- Do not execute package lifecycle hooks or build scripts during pin resolution.
- Do not expose credentials in pin records or evidence; redact tokens and private registry secrets.
- Prevent downgrade attacks with explicit policy, minimum-version constraints and reviewed exceptions.
- Record exceptions with scope, rationale, approver, expiry and audit evidence. Expired exceptions revert to enforcement.
- Avoid time-of-check/time-of-use gaps: bind verification to the exact fetched object/digest consumed by the build.
- A failed verification must not fall back to an unpinned latest version.
- Support offline verification from a previously admitted, integrity-checked cache; cache presence alone is not proof of trust.

## Acceptance criteria

The engines are not complete until all of the following are demonstrated:

1. A version constraint can be resolved into a reviewable immutable pin record.
2. Pin changes are authorized, diffable and auditable.
3. A valid pinned dependency passes verification.
4. A modified version, commit, digest, lockfile or mutable reference is detected.
5. Strict mode blocks the protected workflow on mismatch or missing required evidence.
6. Audit mode reports the same mismatch without claiming enforcement.
7. Transitive dependencies are covered for each adapter that claims transitive coverage.
8. Build provenance ties the resulting artifact digest to the verified pin set.
9. Secrets are absent from records, logs and evidence.
10. Unit, schema, adapter fixture, integration and end-to-end tests cover supported paths.
11. Documentation identifies unsupported ecosystems and all intentional exceptions.
12. No adapter silently changes the canonical pin set.

## Delivery plan

- Phase 1: finalize schema, policy vocabulary, scope precedence, threat model and test fixtures.
- Phase 2: implement the Pinned Version Engine core and a narrow first adapter set (Git commit pins and workflow action pins are recommended starting points).
- Phase 3: implement the Version Pinned Engine verifier and audit/strict modes against the same fixtures.
- Phase 4: wire verification into FSA source admission, CI/build, artifact promotion and release workflows.
- Phase 5: expand package ecosystem adapters only with conformance tests and documented coverage.
- Phase 6: integrate BDFS qualification and KPort delivery evidence as external contract inputs, without duplicating their responsibilities.

## Current implementation status

The first implementation slice is now present on the feature branch:

- A versioned JSON Schema and canonical empty pin baseline are provided.
- The Pinned Version Engine CLI can write a separate, reviewable GitHub Actions pin proposal from an explicitly supplied full commit SHA. It does not resolve remote tags, mutate the canonical baseline, or approve its own proposal.
- The Version Pinned Engine validates the pin-set structure and audits GitHub Actions `uses:` references for mutable refs, missing approved pins and drift.
- Approved pins require approval metadata; proposed pins are never treated as enforcement baselines.
- A dedicated CI workflow runs validation, audit mode and regression tests. Audit mode is advisory and does not block.
- The initial adapter parses GitHub Actions workflow YAML with PyYAML's safe node composer. It traverses nested mappings/sequences and aliases, ignores comments naturally, preserves source locations, and rejects malformed YAML, duplicate mapping keys, recursive aliases and non-scalar `uses` values. It does not evaluate GitHub expressions, resolve generated workflow sources, or claim package-manager, transitive dependency, OCI, arbitrary source checkout, artifact or deployment coverage.

This is a foundation, not completion of the full engine roadmap. Strict mode is opt-in and must not be enabled for protected workflows until verified approved pins cover their action references and expression/generated-source handling is explicitly addressed. PyYAML is installed as a pinned CI-only dependency; no application runtime dependency or lockfile was changed.
