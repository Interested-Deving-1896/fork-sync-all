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
