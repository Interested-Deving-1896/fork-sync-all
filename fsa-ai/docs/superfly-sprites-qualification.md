# FSA-AI: Superfly / Sprites integration qualification

**Status: proposal only.** This document establishes an FSA-AI workstream entry; it does not install plugins, register an engine, connect an account, or execute remote workloads.

## Purpose

Evaluate the public Superfly agent ecosystem as an optional execution-environment and tool-integration family for FSA-AI. Sprites is a remote execution environment, not a model provider, agent identity system, authorization authority, or replacement for FSA policy.

## Candidate source repositories

| Repository | Candidate capability | Initial disposition |
|---|---|---|
| https://github.com/superfly/pi-sprites | Pi remote environment extension, checkpoints, services, policy, bootstrap, retained CI, workers, RPC | Highest priority; qualify as Pi downstream environment adapter |
| https://github.com/superfly/pi-durable-sprites | Pi Durable per-conversation Sprite environment | High priority; compare persistence and lifecycle semantics |
| https://github.com/superfly/sprites-js | JavaScript/TypeScript SDK | Candidate implementation dependency after pin/security review |
| https://github.com/superfly/sprites-py | Python SDK | Candidate implementation dependency after pin/security review |
| https://github.com/superfly/sprites-openai-agents | OpenAI Agents SDK sandbox adapter | Reference adapter; preserve framework-specific contract |
| https://github.com/superfly/strands-sprites | Strands sandbox adapter | Reference adapter; review its filesystem/cancellation/output caveats |
| https://github.com/superfly/skills | Agent skills and Fly MCP/plugin integrations | Parse as untrusted skill/tool metadata; split read-only from privileged capabilities |
| https://github.com/superfly/sprites-codex-plugin | Codex plugin marketplace for Fly.io and Sprites | Reference integration; distinct OAuth grants, no grant reuse |

## FSA-AI integration contract

FSA-AI should consume:
- Framework-owned agent, runtime, skill, team, and execution-environment contracts.
- UAAPI provider-neutral model and agent request/response contracts.
- FSA engine/capability registration, workflow binding, policy decisions, audit and evidence contracts.
- BDFS/Incus or another qualified environment provider for local disposable execution.

The runtime adapter must keep these concepts separate:
1. Model/provider selection.
2. Agent framework/runtime selection (Pi, OpenAI Agents, Strands, etc.).
3. Execution environment selection (local Incus/container/VM, Sprites, or another qualified provider).
4. Tool/skill capability grants.
5. FSA authorization and human approval.

FSA-AI must not expose a parallel runner, create an alternate authorization path, or elevate skill/plugin instructions into permissions. FSA #1011 remains the sole authorization authority; #1168 and #1175 remain the canonical registry and workflow-binding gates.

## Required security and operational tests

- Exact source commit/tag, license/notices, dependency lock, SBOM, install scripts, workflows, advisories and upstream provenance.
- No Fly account credentials, API tokens, OAuth grants, SSH agents, GitHub/GitLab tokens, host sockets or sensitive home directories in agent processes or remote guests.
- Network, shell, filesystem, platform control-plane and deployment capabilities default-deny and are independently granted.
- Explicit CPU, memory, disk, process, wall-clock, output, concurrency and cost limits.
- Read-only source input and separate scratch/output locations.
- Checkpoint retention, tenant isolation, data deletion and teardown evidence.
- Cancellation tests that verify remote processes stop; a client-side cancellation signal alone is insufficient.
- Immutable job provenance and artifact hashes.
- Offline mock tests before any live integration.

The upstream Strands adapter documents that its working directory is not a filesystem restriction, output is buffered without a size limit, and cancellation does not prove immediate remote process termination. These behaviors must be covered by conformance tests and cannot be treated as sandbox guarantees.

## Prohibited until separately authorized

No Fly OAuth/account linking, API-token provisioning, secret forwarding, live Sprite creation/deletion, remote command execution, network exposure, deploys, billing-impacting actions, protected workflow dispatch, merges, releases, or mirror propagation. No production activation. Independent human review remains required; AI-generated evidence is not human approval.

## Related tracking

- Framework: https://github.com/Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework/issues/4
- FSA: https://github.com/Interested-Deving-1896/fork-sync-all/issues/1643
- Pi runtime: https://github.com/Interested-Deving-1896/fork-sync-all/issues/1638
- Pi adapter: https://github.com/Interested-Deving-1896/unified-agnostic-api/issues/59
- BDFS isolated runtime: https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/issues/303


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

## Shared contract reference

FSA-AI consumes the provider-neutral execution-environment contract being proposed in [Framework PR #2](https://github.com/Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework/pull/2). The canonical draft files are `docs/execution-environment-contract.md`, `schemas/execution-environment-request.schema.json`, and the synthetic fixture/test set. FSA-AI must not define a competing environment schema, runner or authorization authority. Source-level package/runtime findings and outstanding audit gates are recorded in the Framework's [Superfly source qualification notes](https://github.com/Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework/blob/docs/agent-ecosystem-architecture-20261220/docs/superfly-source-qualification.md).
