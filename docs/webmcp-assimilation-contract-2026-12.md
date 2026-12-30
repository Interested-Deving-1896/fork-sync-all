# WebMCP assimilation and integration contract

**Status:** proposed architecture and evidence baseline; not a claim of completed runtime integration.

## Scope and source provenance

This repository participates in a coordinated WebMCP integration across the Agnostic-Unified-AI-Agent-Framework, FSA, UAAPI, BDFS, KPort, Linux-Kernel-Framework-Manager, Liqxanmod, Liquorix-unified-kernel, and Xanmod-unified-kernel.

Authoritative/specification source:
- [webmachinelearning/webmcp](https://github.com/webmachinelearning/webmcp) — current WebMCP explainer/specification work. The linked spec repository identifies its status as a Community Group draft; treat it as evolving, not a finalized browser standard.
- [GoogleChromeLabs/webmcp-tools](https://github.com/GoogleChromeLabs/webmcp-tools) — developer utilities, WebMCP evaluations, skills, polyfill and demos; its repository declares Apache-2.0.
- [Interested-Deving-1896/webmcp](https://github.com/Interested-Deving-1896/webmcp) — user-owned fork/copy of the explainer source; track against upstream and do not treat it as an independent specification.
- [Interested-Deving-1896/webmcp-tools](https://github.com/Interested-Deving-1896/webmcp-tools) — user-owned fork/copy of the Chrome Labs utilities; preserve upstream attribution and license notices.
- [MiguelsPizza/WebMCP](https://github.com/MiguelsPizza/WebMCP) and [Interested-Deving-1896/WebMCP-alt](https://github.com/Interested-Deving-1896/WebMCP-alt) — historical MCP-B implementation lineage. Its README says the extension is no longer open source and the repository is historical; the inspected LICENSE is AGPL-3.0. Do not copy, vendor, port, or derive code from it without a specific license/provenance review and confirmation that the particular files are distributable.

The two user-owned forks are mirrors/forks for comparison and local experimentation, not separate standards. Maintain upstream commit ancestry, fork delta, license and file-level provenance before any code assimilation.

## Shared integration principles

1. Treat WebMCP as a browser-mediated client-side tool surface complementary to backend MCP and UAAPI adapters, not a replacement for them.
2. Keep the human-facing application authoritative. Tools must call the same validated application operations used by the UI and keep visible state consistent.
3. Separate discovery, schema validation, authorization, invocation, result handling, audit and cancellation.
4. Validate tool names, descriptions, JSON input/output schemas, size limits and result types. Reject unknown or malformed inputs.
5. Respect secure-context, same-origin and cross-origin permission controls. Do not weaken browser isolation or expose internal/private tools by default.
6. Use least privilege and explicit user consent for consequential, external, destructive, financial, account, repository-write, package-install, kernel-install, release or deployment actions. Read-only discovery is the default.
7. Treat page content, tool descriptions, tool results and remote-origin data as untrusted input. Defend against prompt injection and confused-deputy behavior; never let a tool description grant authority.
8. Support cancellation/AbortSignal, timeouts, bounded output, deterministic errors, audit metadata and idempotency where applicable.
9. Keep experimental declarative forms/polyfills behind capability detection and opt-in flags; never assume all browsers implement the same surface.
10. Do not assume WebMCP itself provides backend authentication, identity, authorization policy, durable audit, or a secure agent sandbox.

## Integration lifecycle

- **Inventory:** identify existing browser, MCP, automation, tool-registry and schema components in this repository.
- **Contract:** define provider-neutral tool descriptors and mapping to WebMCP ToolManager, ToolSource, Tool, naturalLanguageProperties, execute() and cancellation semantics.
- **Adapter:** add an optional WebMCP adapter only where this repository owns a browser-facing surface; keep backend APIs independent.
- **Policy:** mediate every invocation through the repository's existing authorization and audit controls.
- **Validation:** add schema conformance, origin/permission, cancellation, malformed-input, prompt-injection, duplicate-registration, navigation/BFCache, error and regression tests.
- **Evaluation:** use WebMCP Evals/skills as optional test references after auditing their current commands, dependencies, licensing and suitability; do not blindly install or execute remote scripts.
- **Release gate:** require independent review, passing relevant CI, documented browser support and explicit authorization for any live side effect.

## Cross-repository contract

Use stable, versioned, provider-neutral capability identifiers. WebMCP-specific browser objects must remain in the browser adapter; domain logic must not depend on window, ToolSource, Chrome extension APIs or a particular polyfill. Backend MCP, HTTP/OpenAPI and CLI adapters should map to the same domain capability definitions without pretending their trust or lifecycle models are identical.

## Acceptance criteria

- Provenance and license recorded for every imported file/dependency.
- No unreviewed MCP-B/AGPL code copied into repositories with incompatible licensing.
- No automatic execution of discovered tools; discovery is not authorization.
- Cross-origin access explicitly scoped and tested.
- Consequential operations require user confirmation and repository policy approval.
- Tests cover schema validation, authorization denial, cancellation, errors, origin isolation and audit events.
- Browser support and native-vs-polyfilled behavior are documented.
- No production activation, releases, deployments, credential changes or privileged live actions occur as part of this integration without separate authorization.

## References

- [WebMCP explainer repository](https://github.com/webmachinelearning/webmcp)
- [WebMCP specification source](https://github.com/webmachinelearning/webmcp/blob/main/index.bs)
- [Google Chrome Labs WebMCP tools](https://github.com/GoogleChromeLabs/webmcp-tools)
- [MCP-B historical repository](https://github.com/MiguelsPizza/WebMCP)

## Repository responsibility
Treat WebMCP as an optional browser automation/provider integration for FSA skills and workflows. Model tool discovery and execution as separately gated capabilities. FSA repository writes, PR/MR updates, dispatches and provider operations must pass #1011 Global Authorization Gate, branch/PR-event containment, least-privilege credential handling and audit requirements. WebMCP must not become a path around FSA policy, protected workflow rules, review requirements or mirror-write boundaries.
