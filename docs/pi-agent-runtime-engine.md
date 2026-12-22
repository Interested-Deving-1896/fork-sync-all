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
