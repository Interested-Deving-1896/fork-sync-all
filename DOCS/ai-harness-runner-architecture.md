# AI harness and per-agent runner architecture

**Status:** first offline registry and compatibility-planning slice. No live agent adapter, runner provisioning, task dispatch, lease, or provider execution is implemented here.

## Separate entities

FSA records distinct layers:

1. **Organization/provider** — the organization supplying models and products.
2. **Model** — a model ID/family and its inference/tool capabilities.
3. **Agent/product** — the agentic application or product.
4. **Harness** — the tool-loop/runtime integration that connects an agent/model to terminal, filesystem, Git, MCP, and other tools.
5. **Runner backend** — the execution host/service type, such as an ephemeral CI job, isolated Incus instance, local process, or remote session.
6. **Per-agent runner profile** — the logical identity that binds an agent to a backend and compatible harnesses, with independent status, capabilities, concurrency and future budget references.
7. **Task/workspace** — a bounded request tied to a repository/workspace identity and immutable source revision.

A harness is not a model, an agent brand, or a runner host. A runner profile is not proof that a runnable adapter exists.

## Canonical registries

| File | Responsibility |
|---|---|
| `config/agent-capability-profiles.json` | Agent/product/model-provider profiles (introduced by the Cohere capability work) |
| `config/ai-harnesses.json` | Harness and protocol-interface inventory with evidence and declared capabilities |
| `config/ai-runner-backends.json` | Shared runner backend types and execution modes |
| `config/ai-runner-profiles.json` | Per-agent logical runner identities, backend/harness bindings, concurrency and evidence |
| `config/ai-execution-plan.example.json` | Non-executable planning request example |

The registries are declarations, not authorization. Statuses are `supported`, `documented-only`, `pending`, `unsupported`, `unavailable`, and `stale`. Unknown is never promoted to supported.

## Harness inventory

OpenCode is registered as `documented-only` with evidence for its MCP client integration and permission controls. Cohere documents North Mini Code compatibility with OpenCode and other coding harnesses. This establishes a model/harness compatibility claim, not an FSA runner adapter or production execution path.

The MCP client record describes a protocol interface. MCP itself is not an agent or a host. An MCP server's available tools, transport, authentication, permissions and egress policy must be separately configured and tested.

## Per-agent runner profiles

The registry gives separate logical profiles to Codex, Claude Code, GitHub Copilot, Cursor, Gemini CLI, Cohere North, Cohere North Mini Code, and ChatGPT Remote. These profiles can later have independent queues, concurrency, budgets, usage attribution, health evidence and adapter versions.

The Cohere North Mini Code profile is linked to OpenCode as `documented-only`, based on Cohere's published compatibility guidance. Other unverified profiles remain `pending`. The Cohere Platform API backend is an inference API, not a terminal or repository runner. The ChatGPT Remote profile remains pending until a supported, automatable execution interface is evidenced; a remote UI/interaction surface must not be mistaken for a persistent host API.

Logical separation does not require one permanently dedicated VM per vendor. The shared Runner Lifecycle & Capacity Engine (#1015) remains responsible for backend inventory, health/readiness, leases, keepalive, capacity and lifecycle. It may schedule dedicated pools where justified, or shared pools only after capability and policy compatibility is proven.

## Deterministic plan-only capability negotiation

Run:

```sh
python3 scripts/ai-execution-plan.py \
  --agents config/agent-capability-profiles.json \
  --harnesses config/ai-harnesses.json \
  --backends config/ai-runner-backends.json \
  --runners config/ai-runner-profiles.json \
  --task config/ai-execution-plan.example.json
```

The planner:
- validates schema versions, stable IDs, references and status values;
- considers only profiles for the requested agent;
- intersects requested harnesses and capabilities across runner profile, backend and harness;
- reports why each candidate is blocked;
- marks a path eligible only if every component is explicitly `supported` and every required capability is present;
- always returns `plan_only: true` and `execution_performed: false`.

An eligible plan is still not authorization to execute. The future execution adapter must call the Global Authorization Gate (#1011), acquire a task lease from the shared Runner Lifecycle & Capacity Engine (#1015), prepare an isolated workspace, run a bounded harness task, collect evidence, verify postconditions, and release/clean up. This PR does not implement those side effects.

## Existing FSA owners and overlap resolution

- #717/#718: provider-neutral agent integration and MCP are architecture proposals; they are not a deployed agent server.
- #882: `scripts/agent_runtime_lifecycle.py` is a provider-injected hosted-environment lifecycle service boundary. It has no production adapter and is not the AI task scheduler or runner lifecycle manager.
- #883: documents the difference between runner queue monitoring and a persistent ChatGPT Remote host, and identifies the health-observation gap.
- #884: adds the fail-closed runner-status observation correction; keep it as the source of the observation contract and validate its exact PR head before relying on it.
- #1011: sole global authorization/control-plane owner.
- #1015: intended single owner for runner inventory, health/readiness, leases, keepalive, capacity and lifecycle.
- #1014: worktree task leases; integrate with these rather than duplicating workspace ownership.
- #962: top-level discover → plan → authorize → execute → verify → reconcile/report lifecycle.

Do not create a second scheduler, runner registry, credential broker, lifecycle journal, workspace allocator, or authorization authority.

## Safety and remaining work

- All current entries are declarative; no live adapter is marked supported by this slice.
- No API key or secret value belongs in any registry, task manifest, log, artifact or evidence record.
- No workflow dispatch, runner provisioning, queue cancellation, cloud resource creation, repository write, merge, deployment or mirror propagation occurs.
- The next implementation stage is fake/offline lifecycle adapters and contract tests for leases, cancellation, expiry, retry/idempotency, checkpoint/resume, resource budgets, secret redaction, workspace isolation, artifact provenance and cleanup.
- Real Cohere, ChatGPT Remote and other vendor adapters require official interface verification, separate adapter tests, opt-in configuration and the existing authorization boundary.
