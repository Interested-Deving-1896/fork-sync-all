# AI agent badges

Fork-Sync-All uses provider-neutral README badges instead of treating one hosted
development environment as the universal entry point. The primary **AI agent
ready** badge describes repository compatibility; the badges beside it are
shortcuts to supported agent surfaces, not claims that a provider authored or
endorses the project.

The machine-readable registry is `config/ai-agent-badges.json`. Add or retire an
entry there rather than adding provider-specific conditionals to README scripts.
The first badge is the repository compatibility marker; **Cohere is second** as
a model-provider badge, followed by the existing coding-agent launch badges.
Cohere is a model/API provider, not itself a coding-agent interface. The badge
links to Cohere's model catalogue and does not assert that every model is
available through every agent, plan, region, or deployment.

Each registry entry carries a `kind` where known (`model-provider` versus an
agent/product integration), a synopsis, model families, strengths, evidence
level, official evidence URL, verification date, and caveats. Provider model
availability changes; treat the official catalogue as authoritative and the
registry timestamp as the date of last review. `scripts/agent-badge-registry.py`
validates and renders the managed Markdown and removes legacy Ona badges.

## Provider and agent glossary

| Entry | Kind | Best suited for | Evidence |
|---|---|---|---|
| Cohere | Model provider | Tool-using applications, RAG, embeddings, reranking, multilingual generation, and agentic coding models | Documented model catalogue; verify deployment/account availability |
| OpenAI Codex | Coding agent | Multi-step repository work, implementation, tests, and review across cloud/connected hosts | Product integration; model availability is account-dependent |
| Claude Code | Coding agent | Terminal-centric coding, repository exploration, and multi-step implementation | Product integration; model availability is account-dependent |
| GitHub Copilot | Coding agent | IDE/repository assistance, code review, and GitHub-native workflows | Product integration; model availability varies by plan and surface |
| Cursor | Coding agent/editor | Interactive codebase editing and background-agent workflows | Product integration; model availability varies by plan |
| Gemini CLI | Coding agent/CLI | Terminal-based repository tasks and tool-assisted coding | Product integration; model availability depends on configuration |

Cohere's official catalogue currently documents the Command, North, Embed,
Rerank, Aya, Parse, and Transcribe families. These serve different roles:
Command/North for generation and agentic coding, Embed for vector representations,
Rerank for relevance ordering, Aya for multilingual generation, Parse for
structured document extraction, and Transcribe for audio transcription. Consult
[the live Cohere model catalogue](https://docs.cohere.com/docs/models) for exact
model IDs, lifecycle status, modalities, and deployment availability; this
README does not freeze a model list that can become stale.

## Desktop and mobile capabilities

| Provider | Desktop/web | iOS | Android | Mobile behavior |
|---|---|---|---|---|
| OpenAI Codex | Cloud or a connected Mac/Windows host | Supported | Supported | Start, steer, approve, and review cloud or remote tasks |
| Claude Code | Web, desktop, cloud, or SSH | Supported for documented remote sessions | Not documented here | Monitor cloud sessions or remotely control a supported session |
| GitHub Copilot | GitHub, Copilot app, IDE, or CLI | GitHub Mobile | GitHub Mobile | Repository chat; supported CLI sessions can be steered remotely |
| Cursor | Desktop or web background agents | PWA | PWA | Start background agents and hand work back to desktop |
| Gemini CLI | Local terminal or Cloud Shell | No coding-agent mobile control documented | No coding-agent mobile control documented | Use the terminal surface; the consumer Gemini app is not a CLI remote control |

Mobile capability is metadata, not an emulation layer. Each provider owns its
authentication, relay, approvals, and remote-execution security. Fork-Sync-All
therefore uses normal HTTPS launch links and records provider capabilities
without proxying credentials or exposing an agent server publicly.

For Codex, the phone is a control plane: work runs in Codex Cloud or on the
connected computer. Pair a trusted iOS or Android device from the ChatGPT
desktop app under **Settings → Connections → Control this Mac or PC**. Keep a
connected host awake and online for host-backed work; cloud tasks do not require
the computer to remain awake.

## Adding another provider

Add a unique provider object with an HTTPS badge image, launch URL, supported
surfaces, mobile mode, and official documentation URL. Providers are disabled
by setting `enabled` to `false`. Validate and preview the result with:

```bash
python3 scripts/agent-badge-registry.py validate
python3 scripts/agent-badge-registry.py render \
  --repo-url https://github.com/OWNER/REPOSITORY
```

Keep README image URLs on trusted hosts such as `img.shields.io`, and do not
invent repository deep links for providers that do not document one.
