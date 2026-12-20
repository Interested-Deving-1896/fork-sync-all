# FSA-AI architecture

FSA-AI is the FSA-specific downstream integration layer for
[Agnostic-Unified-AI-Agent-Framework](https://github.com/Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework).
The first implementation lives at `fork-sync-all/fsa-ai/`; a standalone
`Interested-Deving-1896/FSA-AI` repository is a later packaging milestone.

## Dependency direction

```text
BDFS Blended Namespace
          |
          v
Agnostic-Unified-AI-Agent-Framework
          |
          v
fork-sync-all/fsa-ai/
          |
          v
Fork-Sync-All engines and control plane
```

The upstream framework owns reusable, provider-neutral agent contracts,
identity/discovery, orchestration, memory/context, policy interfaces,
runtime abstractions, evaluation and observability. Its Blended Namespace AI
Agent Unification must permanently use BDFS Blended Namespace as its
foundational namespace architecture.

FSA-AI owns FSA-specific engine bindings, lifecycle adapters, repository/PR/CI
workflows, reviewer orchestration, evidence reporting and policy translation.
Fork-Sync-All retains ownership of the engine registry, runners, worktree
leases, workflow dispatch, platform adapters, repository lifecycle and
Global Authorization Gate (#1011).

## Existing capabilities to compose

FSA-AI must integrate with existing FSA capabilities rather than duplicate them:

- AI Agent Chainloader foundation — PR #1387.
- Mock-only Delegation Runtime — PR #1393 (fixture/mock execution only).
- AI harness and runner profiles — PRs #1170 and #1172.
- Runner inventory/capacity — #1015; worktree leases — #1014.
- Global Authorization Gate — #1011.
- Existing BDFS integration.

These references do not imply that draft PRs are merged or that production
execution adapters are available.

## BDFS namespace rules

Use native BDFS mount semantics only when the host actually supports and has
activated the required mount. Remote/non-Linux clients require an authenticated
namespace service or gateway adapter with explicit capability reporting.
Fail closed when namespace identity, authorization or backing state is
uncertain; do not silently substitute an unrelated filesystem.

## Upstream synchronization

The machine-readable relationship is
[`fsa-ai/config/upstream.yml`](../fsa-ai/config/upstream.yml).

The upstream revision remains unpinned until a reviewed immutable commit is
selected. Automatic pulls, pushes and mirror propagation are disabled. Changes
flow through reviewed PRs; conflicts stop and produce a report rather than
silently overwriting either side.

## Initial safety boundary

This foundation is offline and report-only. It does not call providers, read
credentials, execute tools or shell commands, dispatch workflows, mutate
repositories, write mirrors, release, deploy or activate production services.
FSA #1011 remains the sole authorization authority. All live operations remain
separately gated.
