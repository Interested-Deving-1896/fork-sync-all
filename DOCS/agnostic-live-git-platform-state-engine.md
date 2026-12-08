# Agnostic Live Git Platform State Engine

**Capability ID:** \`git-platform.live-state\`  
**Contract version:** \`1.0\`  
**Initial delivery:** offline normalizer and reconciler over captured JSON evidence

## Purpose

Provide one provider-neutral evidence and comparison layer for the observed state of supported Git platforms. The engine preserves provider-native identities and semantics while making coverage, freshness, provenance and uncertainty explicit.

The first implementation is deliberately offline. It consumes captured JSON only; it does not connect to GitHub, GitLab, Gitea, Forgejo or any other service.

## Responsibilities

1. Validate and normalize captured platform snapshots.
2. Preserve provider, instance, resource type and provider-native object ID.
3. Remove secret-like fields before retaining or hashing captured attributes.
4. Record observation time, access state, resource-type coverage and pagination completeness.
5. Compare desired resource attributes with captured observations.
6. Report one of: \`verified\`, \`divergent\`, \`stale\`, \`incomplete\`, \`unsupported\`, \`inaccessible\`, or \`unknown\`.
7. Produce deterministic snapshot digests for equivalent normalized input.

Initial resource families may include repositories, refs/branches/tags, commits, issues, discussions, pull/merge requests, reviews, workflow runs, pipelines, jobs, checks and artifacts. A provider adapter must declare which resource families it supports; absence outside declared coverage is never treated as proof of deletion.

## Non-responsibilities

This engine is not:
- a provider connector or live API collector;
- an authorization authority or credential store;
- a workflow dispatcher, scheduler or execution engine;
- a mutation, repair, mirror or deployment engine;
- a replacement for repository discovery/checkpoint storage;
- a second engine registry, workflow registry, or audit journal.

It cannot grant authority to observe or mutate a live provider. Any future live adapter must use the existing connector and global authorization boundaries and must receive separate explicit authorization.

## Lifecycle

\`capture → validate → normalize → correlate → compare → assess freshness/coverage → report\`

The first delivery implements validation, normalization, comparison, freshness and coverage assessment for supplied fixtures. Live capture and cross-provider correlation are intentionally deferred.

## Evidence semantics

- **Provider identity:** provider and instance are part of the observation identity.
- **Native identity:** native IDs are preserved; IDs from different providers are not presumed equivalent.
- **Freshness:** timestamps must include a timezone. Future timestamps are \`unknown\`; observations older than the configured maximum age are \`stale\`.
- **Coverage:** both overall coverage and pagination must be complete before absence can be interpreted as divergence.
- **Inaccessible:** an inaccessible source is reported as such, never as empty.
- **Unsupported:** a resource explicitly marked unsupported is not compared.
- **Unknown:** missing, malformed or future-dated evidence does not become a positive assertion.
- **Redaction:** secret-like keys are omitted recursively before output and digest calculation.
- **Execution:** output always declares \`execution_enabled=false\` and \`mutation_enabled=false\`.

## Integration boundaries

- **#1149 — Agnostic Git Platform Connector Engine:** future live adapters; no connector is implemented here.
- **#1126 — Live Repository and Checkpoint Engines:** reuse repository/checkpoint ownership rather than duplicate it.
- **#1168 — canonical engine registry:** registration is a separate integration step.
- **#1175 — workflow-to-engine bindings:** workflow activation is a separate integration step.
- **#1237/#1248 — operation identity and evidence:** align future evidence references with the canonical operation model.
- **#962 — Self-Operation lifecycle:** adopt discover → plan → authorize → execute → verify → reconcile/report at orchestration level.
- **#1011 — Global Authorization Gate:** this implementation does not bypass or alter the gate.

## Local use

Normalize a captured fixture:

\`\`\`sh
python3 scripts/live_platform_state.py tests/fixtures/live-platform-state/observed.json --normalize
\`\`\`

Reconcile it against desired state:

\`\`\`sh
python3 scripts/live_platform_state.py tests/fixtures/live-platform-state/observed.json --desired tests/fixtures/live-platform-state/desired.json
\`\`\`

Run focused tests:

\`\`\`sh
python3 -m pytest -q tests/test_live_platform_state.py
\`\`\`

No network access or credentials are required for any of these commands.

## Acceptance criteria for this offline slice

- Versioned schema and deterministic normalizer exist.
- Native provider identities are retained.
- Secret-like keys are removed before hashing/output.
- Freshness, access, pagination and resource-type coverage gate conclusions.
- All seven outcome classes are representable.
- Tests use synthetic fixtures only.
- No connector, credential, network, dispatch, writer, registry or workflow activation is introduced.
