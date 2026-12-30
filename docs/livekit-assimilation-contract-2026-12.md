# LiveKit ecosystem assimilation contract

**Status:** Research and architecture baseline; no runtime integration is enabled by this document.  
**Upstream organization:** https://github.com/livekit  
**Primary references:**
- LiveKit server: https://github.com/livekit/livekit
- LiveKit Agents: https://github.com/livekit/agents
- LiveKit documentation: https://docs.livekit.io/intro/about/
- LiveKit Agents documentation: https://docs.livekit.io/agents/

## Upstream capability summary

LiveKit provides real-time audio, video and data transport built around WebRTC, including rooms, participants, media tracks, agent dispatch, SDKs, server APIs, SIP and optional cloud services. LiveKit Agents adds agent-session orchestration, speech input/output, turn handling and tool integration. These are complementary real-time capabilities, not replacements for this repository's core responsibilities.

The LiveKit server and Agents framework identify Apache-2.0 licensing in their repositories. This is not a blanket license conclusion for the entire LiveKit organization: individual repositories, models, model assets, plugins, generated artifacts and cloud services may have separate terms. Verify the exact source revision and file-level notices before vendoring or redistributing anything.

## Repository-specific integration boundary

Treat LiveKit repositories and SDKs as registered upstream dependencies/imports, not as repositories to mirror or install automatically. Add future provider/skill metadata for LiveKit documentation discovery, repository inventory, release/provenance checks and optional agent-session orchestration. Every write, dispatch, webhook action and remote tool invocation remains governed by FSA #1011, PR-event containment, least privilege and explicit authorization. No mirror propagation, token rotation, deployment, or live LiveKit account mutation.

## Shared integration contract

Any future adapter should:
1. Keep LiveKit optional and behind a provider-neutral interface; core functionality must work without a LiveKit server or cloud account.
2. Separate control-plane operations (room creation, dispatch, moderation, egress, SIP) from media/data-plane transport.
3. Authenticate server-to-server with least-privilege credentials; never embed API secrets in browser/mobile clients, logs, fixtures or committed configuration.
4. Treat room membership, participant identity, webhook payloads, media content and agent/tool outputs as untrusted input. Verify webhook signatures, replay protection and event timestamps before acting.
5. Require explicit capability scopes and policy checks for recording, egress, SIP/telephony, moderation, participant control and external tool invocation.
6. Define timeouts, cancellation, retries, idempotency keys, backpressure, reconnection and bounded resource use.
7. Provide deterministic mock/fake providers and contract tests; CI must not require live credentials, external rooms or production services.
8. Record upstream repository, immutable commit/tag, package versions, license/SPDX identifiers, notices, checksums and transitive dependency provenance.
9. Keep telemetry privacy-aware: redact credentials and sensitive media metadata; do not persist media by default.
10. Make unsupported features explicit; never report a simulated or unavailable provider operation as successful.

## Proposed staged work

- **Stage A — inventory:** enumerate relevant LiveKit repositories and exact licenses, release cadence, supported runtimes/architectures, dependency trees and security posture.
- **Stage B — contracts:** define provider-neutral schemas and capability negotiation in UAAPI, with Agent Framework orchestration consuming those contracts.
- **Stage C — adapters:** add optional LiveKit adapter(s), fake provider and offline tests; do not add production credentials or enable network side effects in CI.
- **Stage D — downstream integrations:** implement only this repository's bounded role above; kernel repositories remain observational/qualification-only.
- **Stage E — qualification:** independent review, license/provenance review, threat model, contract tests and CI evidence before any promotion beyond draft status.

## Explicit non-goals

This baseline does not copy upstream source, add runtime dependencies, deploy/self-host LiveKit, provision LiveKit Cloud, create rooms, make calls, record media, open firewall ports, install packages, alter kernel source/configuration/patches, change release workflows, or perform production writes. Those actions require separate review and authorization.

## Acceptance criteria

- Provider-neutral schema and adapter contract documented and versioned.
- Fake-provider tests cover success, timeout, cancellation, reconnect, malformed events, authorization denial, replayed webhooks and secret redaction.
- No secrets or live service dependencies required for ordinary CI.
- File-level licensing and provenance reviewed for every imported artifact.
- Independent reviewer approval and all required repository checks pass.
