# FSA-AI — Fork-Sync-All AI integration layer

FSA-AI is the FSA-specific AI-agent integration layer. It lives inside
`fork-sync-all/fsa-ai/` first, following the same in-repository layering
convention used by `fsa-api/`.

Its reusable upstream is
[`Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework`](https://github.com/Interested-Deving-1896/Agnostic-Unified-AI-Agent-Framework).
FSA-AI must consume and extend that framework; it must not fork its generic
agent-runtime responsibilities into a competing implementation.

## Architecture at a glance

```text
Agnostic-Unified-AI-Agent-Framework (upstream)
  reusable agent framework, provider-neutral contracts,
  identity/discovery, orchestration, policy, memory/context,
  runtime abstractions, evaluation and observability
                         |
                         | reviewed, pinned upstream integration
                         v
fork-sync-all/fsa-ai/ (FSA-specific downstream layer)
  FSA engine bindings, FSA lifecycle and policy integration,
  repository/PR/CI workflows, reviewer orchestration,
  FSA evidence and authorization adapters
                         |
                         v
Fork-Sync-All control plane
  engine registry, Full Pipeline, runners, GitHub/GitLab,
  repository lifecycle and Global Authorization Gate (#1011)
```

The later standalone `FSA-AI` repository is a second delivery form of this
same downstream layer. It is not a new upstream and must not become a second
source of truth. The in-repository implementation is the first milestone.

## Non-negotiable foundation

The framework's Blended Namespace AI Agent Unification must use the BDFS
Blended Namespace as its foundational namespace architecture. FSA-AI inherits
that requirement and must not substitute an unrelated filesystem or namespace
model. Where native BDFS mounting is unavailable, integrations must use an
explicit authenticated adapter/gateway and must not claim native mount
semantics.

BDFS provides namespace and filesystem semantics. The AI framework provides
agent capabilities and orchestration. FSA provides the FSA-specific engine,
workflow, lifecycle, evidence and authorization integration.

## Ownership boundaries

| Area | Owner |
|---|---|
| Provider-neutral agent contracts and reusable framework | Agnostic-Unified-AI-Agent-Framework |
| BDFS Blended Namespace foundation | BDFS; consumed by the upstream framework |
| FSA-specific agent profiles, engine bindings and workflows | `fsa-ai/` |
| FSA engine registry, runners, workflow dispatch and lifecycle | Fork-Sync-All |
| FSA global authorization policy | FSA #1011 |
| Future standalone packaging of the FSA-specific layer | `Interested-Deving-1896/FSA-AI`, downstream of the framework |

Do not duplicate FSA's existing Chainloader, mock-runtime, runner-profile,
engine-registry, or authorization ownership. FSA-AI composes those capabilities
through explicit contracts and reviewed adapters.

## Existing FSA capabilities to compose

The initial integration must inventory and reuse, rather than silently replace:

- FSA AI Agent Chainloader foundation (PR #1387).
- Agnostic Mock-only Delegation Runtime (PR #1393), which is mock-only.
- AI harness and runner profile work (PRs #1170 and #1172).
- Runner inventory/capacity lifecycle (#1015) and worktree lease ownership
  (#1014), without creating competing schedulers or lease managers.
- Global Authorization Gate (#1011), which remains the sole FSA authorization
  authority.
- BDFS integration and the existing FSA BDFS subsystem.

## ARTEX security-assessment integration

ARTEX is an optional external security-assessment capability, not a default
FSA-AI runtime or automatically enabled scanner. Its first integration is
offline descriptor/evidence-contract work only. See
[`integrations/artex/README.md`](integrations/artex/README.md) for the
upstream/fork provenance, adapter boundary, AGPL-3.0 review requirements,
BDFS evidence mapping, and explicit prohibition on active scans or tool
execution. Any future FSA-mediated assessment must independently satisfy
ARTEX's own controls and FSA #1011 target/operation authorization.

## ARTEX offline contracts

Versioned JSON Schemas define the static ARTEX capability descriptor and offline evidence-import envelope:

- `schema/artex-capability-descriptor-v1.schema.json`
- `schema/artex-evidence-import-v1.schema.json`

Fixture records live under `tests/fixtures/`. The Ruby tests assert the
offline-only posture, BDFS namespace authority, immutable source-revision
shape, quarantined trust state, and SHA-256 integrity of the fixture evidence
bytes. The Python conformance runner validates both schemas against the
Draft 2020-12 meta-schema, checks fixtures with format validation, and rejects
adversarial mutations including enabled execution, unpinned revisions,
unknown fields, timezone-less timestamps, path traversal, malformed digests,
and oversized target-scope fields. The sample revisions are synthetic test
values, not approved upstream pins. The tests do not connect to ARTEX, parse
unbounded exports, access targets, or execute tools.

## Contract validation

The upstream relationship and safety posture are defined by
[`config/upstream.yml`](config/upstream.yml) and constrained by
[`schema/upstream.schema.json`](schema/upstream.schema.json). The
standard-library Ruby validator enforces the security-critical invariants and
the fixture tests exercise valid and deliberately unsafe configurations.

Run locally from the repository root:

```sh
ruby fsa-ai/scripts/validate_manifest.rb
ruby fsa-ai/tests/test_manifest.rb
python3 -m pip install jsonschema==4.25.1
python3 fsa-ai/scripts/validate_artex_schemas.py
```

The `FSA-AI Contract` pull-request workflow runs these checks when FSA-AI
files change. This validates the manifest and static JSON contracts only; it
does not prove that upstream framework adapters, BDFS runtime connectivity,
or live execution are operational.

## Current implementation status

This directory establishes the architecture, downstream manifest and offline
validation contract. It does not yet claim a production agent runtime,
provider SDK integration, live tool execution, MCP registration, automatic
upstream synchronization, or completed BDFS runtime connectivity.

The upstream framework revision is intentionally recorded as
`pending-reviewed-pin` until a specific upstream commit has been inspected
and accepted. Never track an unpinned moving branch in a production build.

## Development sequence

1. Establish this in-repository downstream boundary and ownership contract.
2. Inspect and pin a reviewed upstream framework commit.
3. Maintain offline schemas, validators, fixtures and conformance tests for the
   framework-to-FSA integration.
4. Bind the framework to FSA's existing chainloader, mock runtime, runner
   profiles, BDFS services and engine registry through explicit adapters.
5. Add read-only FSA integration and evidence reporting.
6. Prove deterministic end-to-end behavior with fixtures and CI.
7. Propose live execution separately, behind #1011 and all required runner,
   credential, provider and workflow gates.
8. Extract/package this same downstream layer as the independent
   `FSA-AI` repository, retaining the upstream relationship and pinned
   compatibility contract.

## Safety and authorization

All initial work is offline, deterministic and non-production. No provider
credentials are read or added; no external agent is invoked; no shell/tool
execution, workflow dispatch, repository mutation, mirror write, release,
deployment, or production activation is enabled by this layer.

Merges, live provider writes, protected workflow dispatch, credential changes,
mirror propagation, releases, deployments and production activation remain
separately gated under FSA #1011 and applicable repository policy.
