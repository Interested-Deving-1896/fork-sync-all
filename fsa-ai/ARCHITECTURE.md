# FSA-AI architecture

## 1. Purpose

FSA-AI connects the reusable Agnostic-Unified-AI-Agent-Framework to
Fork-Sync-All's engine and workflow environment. It is a downstream integration
layer, not a replacement for either the upstream framework or FSA's existing
execution/control-plane engines.

## 2. Dependency direction

```text
BDFS Blended Namespace
          |
          v
Agnostic-Unified-AI-Agent-Framework
          |
          v
fork-sync-all/fsa-ai
          |
          v
Fork-Sync-All engines and control plane
```

The dependency direction is deliberate:

- The upstream framework must remain usable without FSA.
- FSA-AI may depend on upstream framework contracts and versioned capabilities.
- The upstream framework must not acquire FSA-specific dependencies.
- FSA-AI may call FSA capabilities through reviewed adapters, but must not
  duplicate their ownership.
- A downstream change that is generally useful belongs upstream through a
  separate reviewed contribution; an FSA-only change stays downstream.

## 3. Responsibility split

### Upstream framework

Owns reusable agent concepts and contracts:

- Agent identity, registration and discovery abstractions.
- Provider-neutral agent and model interfaces.
- Orchestration and delegation contracts.
- Memory, context, artifact and provenance abstractions.
- Capability, policy and permission interfaces.
- Runtime and sandbox interfaces.
- Evaluation, conformance, observability and audit interfaces.
- BDFS Blended Namespace integration as the required namespace foundation.

### FSA-AI downstream layer

Owns FSA-specific composition:

- Mapping framework agent identities to FSA engine identities.
- Mapping framework capabilities to FSA engine manifests and profiles.
- FSA task and lifecycle adapters.
- Repository, pull-request, issue and CI analysis workflows.
- Human Reviewer Engine and AI Agent Reviewer Engine coordination.
- FSA-specific evidence, provenance and status reporting.
- Read-only integration with FSA registries and control-plane APIs.
- FSA policy translation, always delegating final authorization to #1011.

### Fork-Sync-All control plane

Retains ownership of:

- Canonical engine registry and registration/binding lifecycle.
- Runner inventory, capacity, health, leases and worktrees.
- Workflow definitions, dispatch gates and Full Pipeline sequencing.
- GitHub/GitLab and other forge adapters.
- Repository creation, import, mirror and synchronization engines.
- Global Authorization Gate #1011.

FSA-AI must not become a parallel engine registry, runner scheduler,
worktree manager, token manager, or workflow dispatcher.

## 4. BDFS namespace contract

The framework's Blended Namespace AI Agent Unification is permanently based on
BDFS Blended Namespace. FSA-AI consumes that contract unchanged.

- Use native BDFS namespace/mount semantics only when the required host
  capabilities and mount are actually available.
- For remote or non-Linux clients, use an authenticated namespace
  service/gateway adapter with explicit capability reporting.
- Preserve namespace identity, path semantics, access policy and provenance
  across adapter boundaries.
- Fail closed when namespace identity, access rights, or backing state cannot
  be established.
- Do not silently fall back to an unrelated local directory or claim equivalent
  semantics.

## 5. Execution stages

| Stage | Initial mode | Exit condition |
|---|---|---|
| Discover | Read-only | Sources and revisions identified |
| Negotiate | Offline plan | Capability intersection is explicit |
| Authorize | Report-only | #1011 decision recorded; no implied approval |
| Execute | Mock/fixture only | Deterministic fixture contract passes |
| Verify | Offline/read-only | Evidence and provenance are complete |
| Publish | Draft PR/report only | Human review; no merge or deployment |

A successful plan is not authorization to execute. A mock runtime result is not
evidence that a production provider or runner is operational.

## 6. Upstream/downstream synchronization

- Record an immutable upstream commit SHA and the compatible contract version.
- Update the pin only through a reviewed PR.
- Keep FSA-specific files under `fsa-ai/`; do not edit upstream-owned files
  through downstream synchronization.
- Send generally reusable improvements upstream as independent PRs.
- Apply upstream changes downstream only after compatibility checks.
- Detect divergent edits and emit a conflict report; never silently overwrite.
- Require deterministic conformance tests before changing the accepted pin.
- Do not enable scheduled synchronization or push propagation in this
  foundation slice.

## 7. Integration sequence

1. Framework contract and revision audit.
2. Versioned FSA-AI integration manifest and schema.
3. Offline agent/engine mapping and fixture-backed validation.
4. Read-only FSA registry and BDFS adapter contracts.
5. Mock execution through existing FSA mock-runtime interfaces.
6. CI conformance, security and provenance checks.
7. Draft-only review of any proposed live adapter.
8. Separately authorized activation, if ever approved.

## 8. Authorization invariants

FSA #1011 remains authoritative. Default deny applies to production execution,
live provider/API writes, credential access or rotation, protected workflow
dispatch, repository mutations, mirror writes, releases, deployments and
production activation unless each is separately authorized.

The initial FSA-AI layer does not perform any of those actions.
