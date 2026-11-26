# AI agent badges

Fork-Sync-All uses provider-neutral README badges instead of treating one hosted
development environment as the universal entry point. The primary **AI agent
ready** badge describes repository compatibility; the badges beside it are
shortcuts to supported agent surfaces, not claims that a provider authored or
endorses the project.

The machine-readable registry is `config/ai-agent-badges.json`. Add or retire an
entry there rather than adding provider-specific conditionals to README scripts.
The first badge is the repository compatibility marker; **Cohere is second** as an AI-ecosystem badge, followed by the existing
coding-agent launch badges. Cohere spans model APIs, agent-building, the North
enterprise agentic platform, and North Mini Code for agentic coding. The badge
links to Cohere's product overview; it does not imply these distinct products
are one runtime or that every model is available in every agent, plan, region,
or deployment.

Each registry entry carries a `kind` where known (`model-provider` versus an
agent/product integration), a synopsis, model families, strengths, evidence
level, official evidence URL, verification date, and caveats. Provider model
availability changes; treat the official catalogue as authoritative and the
registry timestamp as the date of last review. `scripts/agent-badge-registry.py`
validates and renders the managed Markdown and removes legacy Ona badges.

## Agent and model catalogue

| Badge / integration | Kind | Synopsis | Supported model families / models | Best-fit workloads | Evidence |
|---|---|---|---|---|---|
| Cohere AI | AI ecosystem (provider + agentic platform + coding model) | Cohere Platform provides model APIs and agent-building; North is an enterprise agentic platform; North Mini Code is a coding model for compatible harnesses | Command, North, North Mini Code, Embed, Rerank, Aya, Parse, Transcribe | Tool use, custom agents, workflow automation, enterprise search, repository-level coding, terminal tasks, RAG, embeddings, reranking, multilingual generation | [Cohere products](https://cohere.com/products); [North Mini Code](https://cohere.com/blog/north-mini-code) |
| OpenAI Codex | Coding agent | Repository agent available through cloud, connected hosts, CLI and IDE surfaces | OpenAI models selectable in Codex; documented current families include GPT-6.2 Astra/Sol, GPT-6.1 Sol/Terra and GPT-6 Luna | Multi-step repository changes, implementation, tests, code review, delegated work | [Codex model guide](https://learn.chatgpt.com/docs/models?surface=app); account and surface dependent |
| Claude Code | Coding agent | Terminal-centric coding agent with supported remote/cloud session workflows | Claude model families selectable by Claude Code (Opus, Sonnet, Haiku; exact versions change) | Codebase exploration, implementation, debugging, refactoring, terminal workflows | [Model selection guidance](https://claude.com/resources/articles/claude-model-and-effort-level-in-claude-code); plan dependent |
| GitHub Copilot | Coding agent | GitHub-native assistant across GitHub, IDE and CLI surfaces | Dynamic catalog spanning OpenAI, Anthropic, Google, xAI, Microsoft and other providers; see official list | Inline coding, repository chat, PR/code review, agentic coding tasks | [Supported model catalogue](https://docs.github.com/en/copilot/reference/ai-models/supported-models); plan/surface dependent |
| Cursor | Coding agent/editor | Code editor and background-agent product with selectable first- and third-party models | Cursor Composer and provider models; exact list changes by plan and entitlement | Interactive codebase editing, agentic implementation, review and background tasks | [Available models](https://prod.cursor.com/help/models-and-usage/available-models); plan dependent |
| Gemini CLI | Coding agent/CLI | Open-source terminal agent with tool-assisted repository workflows | Gemini model family configured for the CLI; exact supported IDs depend on release/configuration | Terminal coding, repository inspection, scripted tool use | [Gemini CLI documentation](https://github.com/google-gemini/gemini-cli/blob/main/docs/index.md) |

**Important:** this table distinguishes the *organization/ecosystem*, *agentic platform*, *coding model*, and *agent interface/harness*. North Mini Code is not itself a full agent runtime: it supplies coding capabilities inside a compatible harness such as OpenCode. The harness supplies execution tools, permissions, and runtime behavior. A product badge does not prove that every model from that provider is selectable in every product. Model lists, access, context windows, pricing, regions, and preview status change; official live catalogues are authoritative. The registry's evidence status is about what FSA has verified, not a provider endorsement.

## Provider and agent glossary

| Term | Meaning | Best suited for |
|---|---|---|
| Agent | Product/runtime that plans and performs tasks using tools | Repository-level workflows, tool execution, iterative implementation |
| Model provider | Organization/API supplying model inference | Model selection, inference, embeddings, reranking, hosted model services |
| Agentic platform | Ready-to-use application for configuring and running agents and workflows | Enterprise assistants, custom agents, connected-data workflows |
| Coding model | Model trained for software engineering tasks; usually runs within an agent harness | Repository-level code changes, terminal tasks, code generation |
| Command | Cohere model family for chat, RAG, tool use, and agent-building | Tool-using applications and agent workflows |
| North | Cohere's enterprise agentic platform and family of purpose-built models | Custom enterprise agents, workflow automation, enterprise search; North Mini Code supports agentic coding |
| Embed | Cohere embedding models | Semantic search, retrieval and classification |
| Rerank | Cohere relevance-ranking models | Improving retrieval ordering without replacing the search index |
| Aya | Cohere multilingual model family | Multilingual generation and language coverage |
| Parse / Transcribe | Document extraction and audio transcription services | Structured document ingestion and speech-to-text |
| RAG | Retrieval-augmented generation | Grounding responses in indexed documents and project evidence |
| Evidence level | FSA's verification state for a capability claim | Preventing inferred or untested support from appearing as verified |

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
