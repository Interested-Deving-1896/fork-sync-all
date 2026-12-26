# Pi agent runtime engine proposal

**Lifecycle: proposed / pending canonical registration.** This document is a design input for #1168 and #1175. It does not register, dispatch, or activate an engine.

## Ownership and integration

- Agnostic-Unified-AI-Agent-Framework owns the canonical agent-runtime lifecycle, capability negotiation, skill interface, and evidence model.
- UAAPI owns provider-neutral model/agent request and response contracts. FSA must consume those contracts rather than maintain another provider/model registry.
- BDFS owns reproducible disposable workspaces and Incus/container/VM lifecycle.
- FSA owns governed workflow orchestration, repository/provider mutations, authorization, audit records, and human review.
- Pi is an optional, pinned execution backend. It is not an authorization engine, reviewer, merge authority, or workflow scheduler.

## Candidate identity

| Field | Proposed value |
|---|---|
| Stable ID | `agent-runtime.pi` |
| Owner | FSA Agent / Runner subsystem |
| Implementation | Interested-Deving-1896/pi |
| Interfaces | UAAPI contract; bounded CLI JSON or RPC adapter |
| Lifecycle | pending |
| Safety class | isolated-execution / untrusted-output |
| Default mode | observe / mock-only |
| Workflow home | to be assigned by #1175 after canonical registration |

The ID and fields above are proposals only. The authoritative registration point and schema must be established by #1168 before this becomes a registry entry.

## Job envelope

Every future invocation must bind:
- repository identity, requested ref, and immutable source head SHA;
- FSA workflow/run ID and originating event;
- framework contract version, adapter version, Pi fork commit, package versions, lockfile digest, and SBOM reference;
- provider/model identity and capability declaration (without secret values);
- prompt/config and skill/tool digests;
- policy decision and capability grants;
- sandbox profile, resource limits, network/filesystem/process policy;
- input/output artifact hashes, timestamps, usage/cost, cancellation and exit status;
- validation evidence and reviewer/evaluator references.

Missing provenance is a failed job, not a warning.

## Containment requirements

Pi's own documentation states it has no built-in permission system for filesystem, process, network, or credential access. It inherits the invoking process's permissions. Therefore:

1. Run only in a disposable, externally enforced BDFS/Incus container or VM.
2. Use a non-root identity and read-only repository input by default; outputs go to a separate scratch mount.
3. Do not mount GitHub/GitLab tokens, SSH agents, cloud credentials, host sockets, or sensitive home directories into the runtime.
4. Disable network by default; any allowlist must be explicit, narrow, time-bounded, and separately reviewed.
5. Apply CPU, memory, disk, process, wall-clock, and output limits outside the agent.
6. Capture redacted logs and immutable artifact hashes, then destroy the environment and verify teardown.
7. Never rely on system prompts or agent instructions as a security boundary.

## FSA policy integration

Pi output is untrusted proposal material. It may produce a patch or suggested issue/PR text, but it cannot:
- authorize or perform a merge;
- bypass #1011 Global Authorization Gate;
- approve its own contribution or satisfy independent human review;
- dispatch protected/live workflows or mutate provider state on its own;
- alter tokens, OAuth clients, repository permissions, branch protection, releases, or deployments.

All actions must be re-evaluated by the existing FSA policy/control plane outside the Pi process. Reuse #1031/#1032 accountability, #1502 AHRE, #1613 independent-review evaluator, and #1623 reviewer routing; AI/CI evidence is not a human approval.

## Registration and rollout gates

1. Complete #1168 canonical engine manifest and define a pending registration/evidence contract.
2. Complete #1175 workflow binding so the engine has one discoverable operational home; no duplicate scheduler/dispatcher.
3. Add offline fixtures for valid, invalid, stale-head, missing-provenance, denied-capability, and timeout cases.
4. Qualify Pi provenance, fork delta, packages, dependencies, license notices, SBOM, and platform support.
5. Implement a mock-only adapter consuming UAAPI schemas.
6. Verify external sandbox enforcement and teardown independently.
7. Keep lifecycle pending until CI evidence and independent review are accepted; enabling execution requires a separate authorization decision under #1011.

## Current state

No Pi process is run by this proposal. No provider calls, credentials, dispatches, repository writes, or live mutations are enabled. This proposal is not a completed FSA engine registration.


## Superfly / Sprites execution-environment qualification

The [superfly organization](https://github.com/superfly) publishes agent-oriented remote-computing integrations. The highest-priority candidates are [pi-sprites](https://github.com/superfly/pi-sprites), [pi-durable-sprites](https://github.com/superfly/pi-durable-sprites), [sprites-js](https://github.com/superfly/sprites-js), [sprites-py](https://github.com/superfly/sprites-py), [sprites-openai-agents](https://github.com/superfly/sprites-openai-agents), [strands-sprites](https://github.com/superfly/strands-sprites), [skills](https://github.com/superfly/skills), and [sprites-codex-plugin](https://github.com/superfly/sprites-codex-plugin).

### FSA and FSA-AI responsibilities

- Treat Sprites as an optional execution environment, not as a model/provider registry or an authorization service.
- FSA owns discovery, engine lifecycle, workflow binding, policy, exact-head evidence, audit and repository delivery.
- FSA-AI consumes FSA's canonical agent/skill/runtime contracts; it must not create an independent runner, bypass #1011, or treat skill instructions as permissions.
- UAAPI owns provider-neutral model and agent API contracts. Keep model selection independent of execution-environment selection.
- Framework owns the environment-neutral agent/runtime abstractions. BDFS must compare Sprites with Incus and local disposable environments rather than introducing a Fly-only dependency.
- Consider pi-sprites and pi-durable-sprites as possible downstream adapters to the existing Pi backend proposal, not as replacements for the Pi runtime.

### Candidate job envelope extensions

For any future Sprite-backed run, record the immutable repository/ref/head SHA; workflow/run and event IDs; FSA engine and adapter versions; upstream source commits, package versions, lockfile and SBOM digests; selected environment and region (where relevant); policy decision; filesystem/network/process grants; timeout, CPU, memory, disk, output and cost budgets; artifact hashes; usage and billing metadata; cancellation request and remote termination evidence; checkpoint references; teardown result; and reviewer/evaluator evidence. Missing provenance or uncertain teardown must fail closed.

### Operational hazards requiring explicit tests

- Persistent environments and checkpoints create data-retention and tenant-isolation obligations.
- SDK access tokens must remain outside agent tool contexts and remote guests.
- The Strands adapter documents that its working directory is not a filesystem boundary, output is unbounded, and cancellation is not proof that remote execution stopped.
- Fly skills expose potentially billable or disruptive operations such as deploys, secrets, networking, machine lifecycle and storage; these must be separate capabilities with confirmation and authorization.
- Fly.io and Sprites plugins have distinct OAuth grants; no grant or token reuse is assumed.
- Remote execution must be isolated from privileged Git credentials, host sockets and sensitive home directories.

Initial integration is source inspection, offline schemas/fixtures and mock adapters only. Exact source pins, license/dependency/security audit, containment proof, bounded cost/resource policy, cancellation/teardown conformance, and independent review precede any live Sprite execution. FSA #1011 remains authoritative; no OAuth, tokens, account linking, live resources, remote commands, deployments, billing-impacting actions, protected dispatch, merges, releases or mirror propagation are authorized by this proposal.


### Initial immutable source snapshot (2026-12-23)

The following are exact upstream main-branch commit snapshots retrieved during this qualification pass. They are audit starting points, not approved dependency pins; re-check before consumption.

| Repository | Commit | License evidence from repository metadata / source |
|---|---|---|
| superfly/pi-sprites | 10dc7fa23194bebe722d06c40b6bbd6eb214a9a1 | MIT |
| superfly/pi-durable-sprites | 1f49eb705aaef82bae8e09c8333f407771e9f7b8 | MIT; LICENSE attributes src/connection.ts to derived pi-env code under MIT |
| superfly/sprites-js | 1128985d1f30c1d4f8afe1812e9a301f12157918 | MIT |
| superfly/sprites-py | 6b59b9929dc1e1c94fac604e14dea5358b67d764 | MIT |
| superfly/sprites-openai-agents | 70214d278706b4cd63365e91f31467d2c2955bd7 | MIT |
| superfly/strands-sprites | 55e3fcbf1ecb129289d2c5435b8e105dc8ab41eb | Apache-2.0 |
| superfly/skills | db0f50b492772ed4cafa011199a088d518262269 | MIT |
| superfly/sprites-codex-plugin | 26eca37b4cdea649867e912014e622651aa3fca6 | MIT |

These SHAs pin the inspected repository snapshots only. Package releases, transitive dependency versions, security advisories, workflow permissions, install scripts, and source provenance still require separate qualification.

## Shared execution-environment contract

The Framework now owns the provider-neutral execution-environment lifecycle and request schema in [Framework PR #2](https://github.com/Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework/pull/2): `docs/execution-environment-contract.md`, `schemas/execution-environment-request.schema.json`, and synthetic mock fixtures/tests. FSA must consume that contract through its existing #1011 authorization gate and #1168/#1175 registry/binding. This FSA proposal must not fork the schema or introduce a parallel runner. The Framework's [Superfly source qualification notes](https://github.com/Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework/blob/docs/agent-ecosystem-architecture-20261220/docs/superfly-source-qualification.md) record initial package/dependency observations and outstanding audit gates.
