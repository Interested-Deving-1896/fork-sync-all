# FSA lifecycle for xnulinux platform support

## Purpose

FSA coordinates the multi-repository lifecycle for xnulinux portability. It is not the hardware implementation and must not become a second source of platform truth.

## Ownership and authoritative inputs

- **xnulinux:** XNU/FKI source, Linux architecture adapters, device bridges, build and runtime tests.
- **BDFS:** authoritative versioned host/device capability schema, inventory adapters and qualification evidence contract.
- **KPort:** build recipes, kernel-ABI-specific artifacts, dependency metadata, SBOM/provenance and distribution.
- **FSA:** repository graph, dependency and consumer reconciliation, workflow orchestration, policy enforcement, evidence freshness, bounded retries and reporting.

The capability contract is consumed from BDFS. Runtime implementation and test results are sourced from xnulinux. Artifact and package results are sourced from KPort. FSA records references and reconciles them; it does not rewrite source evidence as if it had produced it.

## Existing engine ownership

Use the existing engine boundaries rather than introducing overlapping orchestrators:

- Self-Operation / Orchestration (#962) owns lifecycle planning and execution.
- Integration & Activation (#1049) owns dependency activation sequencing.
- Forge Automation Bridge (#1046) owns provider-specific GitHub/GitLab execution adapters.
- Global Authorization Gate (#1011) independently authorizes protected mutations and privileged dispatch.
- Focus and Loop engines remain distinct: Focus bounds objective/scope; Loop bounds retries and detects repeated no-progress behavior.

Do not add a competing master orchestrator or let a provider adapter bypass authorization.

## Lifecycle

1. Discover the xnulinux, BDFS and KPort repositories and resolve exact default-branch commits.
2. Validate the BDFS capability schema and profile structure.
3. Reconcile xnulinux consumers against the schema version and required profile fields.
4. Validate build manifests and KPort recipes against the same profile identity.
5. Run unprivileged static, schema, dependency, and compile checks on available CI runners.
6. Dispatch protected hardware workflows only after the independent authorization gate approves the exact host, workflow, inputs and expected postconditions.
7. Read back workflow run IDs, jobs, artifacts, test reports and commit/profile digests.
8. Promote a profile only when evidence is fresh and all required tests for that capability pass.
9. Reconcile downstream package metadata and consumers; report unsupported or blocked targets explicitly.

## Evidence and idempotency

Each lifecycle record should include:

- A stable operation ID and idempotency key.
- Source repository and commit for xnulinux, BDFS and KPort.
- Capability schema version and profile ID/digest.
- Host kernel, headers, architecture and device identity where hardware execution occurred.
- Workflow/run/job IDs, artifact digests and test outcomes.
- Authorization decision reference for protected operations.
- Start/end timestamps, retry count, terminal state and recovery action.

A repeated workflow dispatch is not proof of progress. Compare the operation ID, exact inputs and resulting evidence before retrying. Stop on stale evidence, mismatched revisions, missing authorization, repeated no-progress outcomes or ambiguous host identity.

## Safety boundaries

- CI on generic runners may validate contracts, manifests, scripts and unprivileged builds.
- Do not insert kernel modules, install system services, mutate host disks, or boot a macOS system disk as an implicit side effect of ordinary CI.
- Privileged hardware tests require explicit, scoped authorization and a dedicated test host.
- Never place secrets or operator macOS media in repository artifacts.
- Keep ARM64 as the current reference profile. Do not advertise x86_64 or other architectures until their adapter and runtime evidence exists.
- FreeBSD and ravynOS remain native lanes; share portable schemas/tests without creating derivative XNU forks.

## Completion criteria

The integration is complete only when schema validation, consumer reconciliation, reproducible build metadata, protected dispatch authorization, evidence readback, failure/recovery behavior, and profile promotion tests are wired and passing. Documentation or a successful workflow dispatch alone does not establish hardware support.

## Initial executable integration delivered

The current implementation PR set now includes:

- BDFS-owned JSON Schema validation for xnulinux capability profiles, with regression tests and CI profile validation.
- xnulinux's read-only `scripts/xnulinux-host-profile.py`, which emits a source-revision-bound candidate profile without privileged operations.
- KPort's `scripts/xnulinux-profile-gate.py`, which rejects candidate-only profiles, stale source revisions, kernel-release mismatches, missing CPU features, unavailable headers, and page-size mismatches before a profile-specific build attempt.
- Dedicated regression workflows for the xnulinux inventory helper and KPort build gate.

FSA remains the coordinating layer. It must consume the immutable commit/profile/evidence references produced by those repositories and must not upgrade a profile state based only on a successful inventory or build-gate invocation. The next FSA automation increment is a bounded consumer-reconciliation workflow that reads the exact PR head SHAs and required-check conclusions from all three repositories, records a single operation ID, and stops on missing, stale, failed, or mismatched evidence. It must not dispatch privileged or live host operations as part of ordinary PR validation.

## Reconciliation manifest contract

The FSA offline evaluator uses the BDFS profile's actual nested schema rather than a flattened approximation. Each repository record must contain a full lowercase Git commit object ID in the repository's native format (40 hexadecimal characters for SHA-1 or 64 for SHA-256) and a non-empty `checks` array. Every required check record must contain `status: "completed"`, `conclusion: "success"`, and `head_sha` equal to that repository record's exact commit.

The BDFS profile envelope is:

```json
{
  "profile_json": "<exact UTF-8 JSON text returned by BDFS>",
  "profile_digest": "<SHA-256 of the exact profile_json UTF-8 bytes>"
}
```

FSA parses the profile text and reads `schema_version`, `xnulinux.source_revision`, `qualification.state`, and `host.kernel_release` from their BDFS-defined locations. The digest is recomputed before reconciliation. KPort artifact evidence must carry the same source revision and profile digest, the matching kernel release, and a SHA-256 artifact digest. The KPort source-bundle builder records the exact profile-byte digest in its provenance manifest.

This is still an offline evidence gate: a future provider adapter must retrieve and authenticate these fields from GitHub Actions/check-run/artifact APIs before creating the manifest. A hand-authored manifest is useful for local validation but is not trusted provider evidence by itself.

## Authenticated provider evidence collector

`scripts/xnulinux/collect-github-evidence.py` is the provider-side adapter for the offline evaluator. It uses the GitHub REST API with `GH_TOKEN` or `GITHUB_TOKEN` to:

1. Read required check-runs for each exact xnulinux, BDFS and KPort commit.
2. Require every configured check name to be completed successfully and bound to the same `head_sha`.
3. Verify that the KPort workflow run is successful, belongs to the exact KPort commit, and comes from `xnulinux-profile-gated-bundle.yml`.
4. Read the BDFS profile JSON and its exact-byte SHA-256 digest.
5. Inspect the downloaded KPort source bundle's embedded provenance and verify its source revision, profile digest and kernel release.
6. Emit the manifest consumed by `reconcile-evidence.py`.

The required check names and repository identities are held in `config/xnulinux-required-checks.json`. To collect evidence after a real profile-gated KPort workflow run, download the artifact from that exact run and invoke:

```sh
python3 scripts/xnulinux/collect-github-evidence.py \
  --operation-id "$OPERATION_ID" \
  --config config/xnulinux-required-checks.json \
  --xnulinux-commit "$XNULINUX_SHA" \
  --bdfs-commit "$BDFS_SHA" \
  --kport-commit "$KPORT_SHA" \
  --kport-run-id "$KPORT_RUN_ID" \
  --profile-json /path/to/bdfs-profile.json \
  --artifact-bundle /path/to/xnulinux-source-bundle.tar.gz \
  --output /path/to/evidence-manifest.json

python3 scripts/xnulinux/reconcile-evidence.py --manifest /path/to/evidence-manifest.json
```

The collector fails closed if any required check is missing, stale, pending or failed; if the BDFS profile is only a candidate; if the KPort run is not from the expected workflow; or if the artifact provenance does not match the profile/source. It does not dispatch workflows or perform protected mutations. A token must be supplied through the GitHub Actions secret/environment configuration, never embedded in the manifest or repository.

## Manual FSA collection workflow

After a supported ARM64 host has produced an independently build-qualified BDFS profile and KPort has completed its profile-gated source-bundle workflow, the FSA `xnulinux Evidence Gate` workflow can be started with the exact three repository commits, the KPort workflow run ID, an operation ID, and the profile JSON. It downloads the named artifact from that run, verifies its SHA-256 sidecar, collects authenticated check-run evidence, reconciles the manifest, and uploads the resulting evidence manifest.

Configure `SYNC_TOKEN` or `GH_TOKEN` as a GitHub Actions secret with read access to the three repositories and KPort Actions artifacts. The workflow falls back to `github.token`, but cross-repository artifact download may require the configured secret. No token is accepted as a workflow input or written to artifacts. The manual workflow fails closed when the profile is candidate-only or any exact-head check/run/artifact evidence is missing.
