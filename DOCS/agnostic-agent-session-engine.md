# Agnostic Agent Session Engine

Tracking issue: #1562. Authorization: bounded offline-first work recorded on #1011 (2026-12-13). Status: initial offline foundation; not registered, activated, or connected to a live provider.

## Purpose and boundary

The engine normalizes provider-neutral agent-session identity, lifecycle observations, capability declarations, continuity references, and evidence links. It is a session lifecycle/observation layer—not an agent executor, model router, harness registry, runner pool, scheduler, workflow dispatcher, credential broker, context store, or authorization authority.

The first adapter profile is GitHub Copilot Agent Sessions. This implementation consumes caller-supplied snapshots only. It does not call GitHub APIs, create or control sessions, inspect private session logs, or infer a public API from the Agents UI.

## Existing ownership to reuse

| Owner | Responsibility | Integration |
|---|---|---|
| #1161 | AI product/agent registry | Reference identity; no product registry here. |
| #1171 | Harness capabilities and runner profiles | Reference harness and runner profile. |
| #1386 | Agent delegation/tool calling | Parent-child task references; no second chainloader. |
| #1053 | Origins preflight/context broker | Consume preflight references. |
| #1330 | Context continuity/handoff | Reference context bundle IDs; no second context store. |
| #882 | Agent runtime lifecycle/provider adapter foundation | Align lifecycle semantics; its PR work is not assumed merged to main. |
| #1015 | Runner lifecycle/capacity/leases | Reference runner profile/lease IDs; no runner manager here. |
| #1237/#1248 | Operation identity/evidence/verification | Reuse operation IDs and evidence semantics. |
| #1136 | Workflow catalog/dispatch | No dispatcher here. |
| #1168/#1175 | Engine manifest/workflow bindings | Registration/binding are later gated steps. |
| #1011 | Sole authorization authority | Future live controls require authorization and writer-boundary rechecks. |
| #962 | End-to-end lifecycle acceptance | Discover, plan, authorize, execute, verify, reconcile/report. |

## Normalized model

The record separates provider/account/repository/workspace/session identity; parent operation and correlation IDs; agent/model/harness/runner profile; immutable base revision; session mode; tool-approval mode; lifecycle state; capability declarations; events; and provenance.

Capability states are supported, unsupported, unknown, or human_mediated. Unknown capabilities remain unknown. A UI control is not proof that a public API exists. The synthetic Copilot fixture leaves session listing, creation, metadata retrieval, steering, resumption, stop, archive, and usage APIs unknown; log review is human_mediated in that fixture only.

## Lifecycle and events

States: created, queued, active, waiting_for_input, completed, failed, cancelled, stopped, archived, stale, unknown, unsupported.

Provider-specific states require documented adapter evidence. Duplicate event IDs are deduplicated within a supplied snapshot and reported. Out-of-order sequence/timestamp evidence is preserved and marked unverified; timestamp comparisons normalize explicit UTC offsets before comparing instants, and events are not silently reordered. Naive timestamps without an offset, malformed types, empty optional identifiers, and unknown fields at contract boundaries are rejected.

Steer, resume, stop, archive, approve, and reject are represented as requested intents with capability status. This offline engine never executes them.

## Privacy and trust

- Private-by-default; no prompts, responses, transcripts, tool arguments, chain-of-thought, or private logs by default.
- The normalizer rejects common transcript/prompt/credential-bearing fields and emits an allowlisted projection.
- Never store secrets, access tokens, passwords, private keys, cookies, or credential-bearing URLs.
- Agent output, tool observations, and provider status are unverified observations.
- Session completed does not mean the task is correct or complete.
- Commits, branches, PRs, checks, and artifacts require independent correlation and verification.
- Session mode does not imply tool permission; tool approval mode does not imply FSA operation authorization.

## Offline implementation

- scripts/agent_session_engine.py — standard-library snapshot normalizer.
- schemas/agent-session-snapshot.schema.json — version 1 input contract.
- tests/fixtures/agent-session-basic.json — synthetic fixture with unknown live-control capabilities.
- tests/test_agent_session_engine.py — privacy, identity, lifecycle, capability, timezone-aware ordering, strict contract validation, and non-activation tests.

Run:
~~~sh
python3 -m pytest -q tests/test_agent_session_engine.py
python3 -m py_compile scripts/agent_session_engine.py
python3 -m json.tool schemas/agent-session-snapshot.schema.json >/dev/null
~~~

## GitHub Copilot adapter evidence

GitHub documentation and supplied screenshots establish an Agents area and Agent Sessions interface with creation, listing/filtering, monitoring, steering, stop/archive, and continuity across supported GitHub clients. Documentation also describes separate session modes and tool-approval modes, plus session logs/metadata.

That evidence does not establish a public API for every UI operation. This adapter contract leaves API support unknown unless an exact documented endpoint or SDK capability is verified. No Copilot session is created, listed, steered, stopped, resumed, archived, or shared by this implementation.

## Future integration sequence

1. Audit exact documented provider APIs and record unsupported, inaccessible, and unknown separately.
2. Align with #882 and harness/runner capabilities in #1171/#1015.
3. Integrate operation identity/evidence using #1237/#1248.
4. Reference #1330 for context handoff and #1053 for Origins preflight.
5. Add provider adapters only after capability and privacy review.
6. Add live controls only under separate exact-scope #1011 authorization, with writer-boundary rechecks and independent postcondition verification.
7. Open any later PR only after PR-event containment and hosted-CI authorization prerequisites are satisfied.

## Explicit non-activation

This branch does not activate a registry entry or workflow binding. It does not dispatch workflows, call provider APIs, create/control sessions, change credentials/settings, merge, deploy, or propagate mirrors. No hosted CI is initiated by this work.
