# Agnostic Git Platform Tracking — State Normalization Component

**Owning engine:** #1410 — Agnostic Git Platform Tracking Engine  
**Component contract:** `git-platform.state-normalization`  
**Contract version:** `1.0`  
**Delivery status:** offline normalizer/reconciler over captured JSON evidence

## Purpose and ownership

This code is a stateless normalization and snapshot-comparison component of the Agnostic Git Platform Tracking Engine (#1410). It is not a second standalone live-state authority. #1410 owns the tracking lifecycle, configured resource scope, incremental observation, event correlation, longitudinal change detection, and publication to consumers.

The component validates and normalizes a supplied provider snapshot, then compares it with a supplied target description. It preserves provider-native identities and reports coverage, freshness, provenance and uncertainty explicitly. It does not decide which resources should be tracked or own their canonical identity/checkpoint lifecycle.

## Responsibilities

1. Validate and normalize captured platform snapshots.
2. Preserve provider, instance, resource type and provider-native object ID.
3. Remove secret-like fields before retaining or hashing captured attributes.
4. Record observation time, access state, resource-type coverage and pagination completeness.
5. Compare supplied target attributes with captured observations.
6. Report one of: `verified`, `divergent`, `stale`, `incomplete`, `unsupported`, `inaccessible`, or `unknown`.
7. Produce deterministic snapshot digests for equivalent normalized input.

Initial resource families may include repositories, refs/branches/tags, commits, issues, discussions, pull/merge requests, reviews, workflow runs, pipelines, jobs, checks and artifacts. A provider adapter must declare which resource families it supports; absence outside declared coverage is never treated as proof of deletion.

## Ownership boundaries and reuse

- **#1410 — Agnostic Git Platform Tracking Engine:** owns the end-to-end tracking lifecycle, configured scope, event/change correlation, longitudinal reconciliation and consumer publication. This component is subordinate to #1410.
- **#1149 — Agnostic Git Platform Connector Engine:** sole provider API/transport, identity and capability-adapter foundation. This component contains no provider client or live collector.
- **#1126 — Live Repository and Checkpoint Engines:** owns canonical normalized repository identity/observations and immutable checkpoints. This component must consume those contracts rather than define a competing identity or checkpoint store.
- **#1460 / PR #1461 — Agnostic Verified Current State:** owns the shared verified-current evaluation semantics, evidence references and independent postcondition rules. The outcomes here are local snapshot-comparison results, not a replacement for that verifier.
- **#1136 — Workflow Dispatch Engine** and **#1156 — Status Checks:** own dispatch/run lifecycle and detailed required-check evaluation; this component only compares supplied observations.
- **#1168 — canonical engine registry:** sole registration authority. No registration is claimed by this component PR.
- **#1175 — workflow-to-engine bindings:** sole workflow-binding authority. No operational binding or activation is claimed.
- **#1237/#1248 — operation identity and evidence:** canonical operation/evidence semantics remain authoritative.
- **#962 — Self-Operation lifecycle** and **#1011 — Global Authorization Gate:** retain orchestration and authorization ownership.

Do not introduce a parallel resource registry, repository identity authority, checkpoint store, event journal, audit journal, scheduler, connector, dispatcher, authorization authority or reporting/dashboard system.

## Lifecycle placement

The component implements only the stateless inner step:

`captured observation → validate → normalize → compare → local result`

The owning #1410 lifecycle remains responsible for:

`scope/discover → observe via #1149 → normalize via this component → correlate/change-detect → checkpoint via #1126 → reconcile → publish/report`

Event ordering, webhook replay/deduplication, cursor management, incremental scans, checkpoint lineage and longitudinal change detection are not implemented here and remain with #1410/#1126.

## Evidence semantics

- **Provider identity:** provider and instance are part of each observation.
- **Native identity:** native IDs are preserved; IDs from different providers are not presumed equivalent.
- **Freshness:** timestamps must include a timezone. Future timestamps are `unknown`; observations older than the configured maximum age are `stale`.
- **Coverage:** both overall coverage and pagination must be complete before absence can be interpreted as divergence.
- **Inaccessible:** an inaccessible source is reported as such, never as empty.
- **Unsupported:** a resource explicitly marked unsupported is not compared.
- **Unknown:** missing, malformed or future-dated evidence does not become a positive assertion.
- **Redaction:** secret-like keys are omitted recursively before output and digest calculation.
- **Execution:** output always declares `execution_enabled=false` and `mutation_enabled=false`.

These results describe only the supplied snapshot and target input. They do not establish global platform completeness, live freshness beyond the supplied timestamp, verified current state under #1460, or authorization.

## Live observation integration

The user has separately authorized bounded read-only GitHub/GitLab observation through the existing #1149 boundary, plus exact registry/binding integration and verification. That authorization does not make this offline component a live adapter.

The currently available #1149 work (draft PR #1151) is still a contract proposal without implemented live HTTP transport/provider adapters. Live collection must therefore remain external/manual until a real #1149 adapter exists and passes read-only conformance. Any future #1410 integration must preserve exact provider/instance scope, immutable native IDs, pagination/cursor completeness, rate-limit and transport outcomes, timestamps, provenance and redaction. No provider write, dispatch, pipeline action, credential/config change, merge, deployment or production activation is included.

## Local use

Normalize a captured fixture:

```sh
python3 scripts/live_platform_state.py tests/fixtures/live-platform-state/observed.json --normalize
```

Compare it against a supplied target description:

```sh
python3 scripts/live_platform_state.py tests/fixtures/live-platform-state/observed.json --desired tests/fixtures/live-platform-state/desired.json
```

Run focused tests:

```sh
python3 -m pytest -q tests/test_live_platform_state.py
```

No network access or credentials are required for these commands.

## Acceptance criteria for this component

- Versioned schema and deterministic normalizer exist.
- Native provider identities are retained.
- Secret-like keys are removed before retention and hashing.
- Freshness, access, pagination and resource-type coverage gate conclusions.
- All seven local outcome classes are representable.
- Tests use synthetic fixtures only.
- No connector, credential, network, dispatch, writer, registry or workflow activation is introduced.
- #1410 remains the owner of the integrated tracking lifecycle and consumes this component without duplicating #1126 or #1460 authority.
